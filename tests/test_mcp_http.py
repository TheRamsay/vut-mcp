import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from vut_mcp.server import parse_http_bind, read_token

TOKEN = "t" * 40
SERVE = "from vut_mcp.server import main; main()"
# Run this checkout's code from a temp cwd, so a developer's .env is not picked up.
ENV = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}


def test_parse_http_bind_loopback_only():
    assert parse_http_bind("127.0.0.1:8319") == ("127.0.0.1", 8319)
    for bad in ("0.0.0.0:8319", "192.168.0.5:1", "127.0.0.1:x", "8319"):
        with pytest.raises(ValueError):
            parse_http_bind(bad)


def test_parse_http_bind_allow_remote():
    assert parse_http_bind("0.0.0.0:8000", allow_remote=True) == ("0.0.0.0", 8000)
    for bad in ("0.0.0.0:x", "8000", ":8000"):
        with pytest.raises(ValueError):
            parse_http_bind(bad, allow_remote=True)


def test_read_token_from_env(monkeypatch):
    monkeypatch.setenv("VUT_MCP_TOKEN", TOKEN)
    assert read_token(None) == TOKEN
    monkeypatch.setenv("VUT_MCP_TOKEN", "short")
    with pytest.raises(ValueError):
        read_token(None)
    monkeypatch.setenv("VUT_MCP_TOKEN", "é" * 40)
    with pytest.raises(ValueError):
        read_token(None)
    monkeypatch.delenv("VUT_MCP_TOKEN")
    with pytest.raises(ValueError):
        read_token(None)


def test_non_loopback_bind_exits(tmp_path: Path):
    r = subprocess.run(
        [sys.executable, "-c", SERVE, "--http", "0.0.0.0:9", "--token-file", "/dev/null"],
        capture_output=True,
        cwd=tmp_path,
        env=ENV,
        timeout=60,
    )
    assert r.returncode == 2
    assert b"loopback" in r.stderr


@pytest.fixture(scope="module")
def http_url(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("http")
    (tmp / "token").write_text(TOKEN + "\n")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    args = ["--http", f"127.0.0.1:{port}", "--token-file", str(tmp / "token")]
    proc = subprocess.Popen(
        [sys.executable, "-c", SERVE, *args],
        cwd=tmp,
        env=ENV,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 30
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            assert proc.poll() is None and time.monotonic() < deadline, "server did not start"
            time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/mcp"
    proc.terminate()
    proc.wait(timeout=10)


def post(url, msg, token=TOKEN):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=json.dumps(msg).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            body = r.read()
            return r.status, json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        return e.code, None


def test_http_requires_token(http_url):
    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    assert post(http_url, ping, token=None)[0] == 401
    assert post(http_url, ping, token="x" * 40)[0] == 401


def test_http_lists_tools(http_url):
    status, reply = post(
        http_url,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "0"},
            },
        },
    )
    assert status == 200 and reply["result"]["serverInfo"]["name"] == "VUT Studis"
    status, reply = post(http_url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert status == 200
    tools = {t["name"]: t for t in reply["result"]["tools"]}
    assert "vut_get_agenda" in tools
    hints = {name: t["annotations"]["readOnlyHint"] for name, t in tools.items()}
    assert {n for n, ro in hints.items() if not ro} == {
        "vut_add_course_note",
        "vut_dismiss_briefing_item",
        "vut_get_change_notifications",
        "vut_get_daily_briefing",
        "vut_get_recent_changes",
    }
