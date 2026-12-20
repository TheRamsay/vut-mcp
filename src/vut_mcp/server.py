import argparse
import asyncio
import hmac
import os
from datetime import date
from pathlib import Path
from typing import cast

from fastmcp import FastMCP
from fastmcp.server.auth.providers.debug import DebugTokenVerifier

from vut_mcp.agenda import build_agenda
from vut_mcp.context import get_moodle_client, get_studis_client
from vut_mcp.payloads import course_points_payload
from vut_studis.notifications import NotificationMode

mcp = FastMCP("VUT Studis")

# Every tool declares whether it changes stored state (course notes, dismissals,
# change-tracking snapshots and delivered notifications).
READ = {"readOnlyHint": True}
WRITE = {"readOnlyHint": False, "destructiveHint": False}
LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}
TOKEN_ENV = "VUT_MCP_TOKEN"


@mcp.tool(annotations=READ)
async def vut_get_agenda(horizon_days: int = 14, force_refresh: bool = False):
    """List a read-only, cross-source agenda of StudIS actions and Moodle deadlines."""
    if (
        isinstance(horizon_days, bool)
        or not isinstance(horizon_days, int)
        or not 1 <= horizon_days <= 90
    ):
        raise ValueError("horizon_days must be between 1 and 90")

    studis_client = get_studis_client()
    moodle_client = get_moodle_client()
    studis_actions, moodle_assignments = await asyncio.gather(
        studis_client.get_pending_actions(
            horizon_days=horizon_days,
            force_refresh=force_refresh,
        ),
        moodle_client.get_assignments(
            course_id=None,
            force_refresh=force_refresh,
        ),
    )
    return build_agenda(
        pending_actions=studis_actions,
        moodle_assignments=moodle_assignments,
        horizon_days=horizon_days,
    )


@mcp.tool(annotations=READ)
async def vut_get_moodle_courses(force_refresh: bool = False):
    """List courses available to the student in VUT Moodle."""
    return await get_moodle_client().get_courses(force_refresh=force_refresh)


@mcp.tool(annotations=READ)
async def vut_get_moodle_assignments(
    course_id: int | None = None,
    force_refresh: bool = False,
):
    """List Moodle assignment deadlines and submission states; read-only."""
    return await get_moodle_client().get_assignments(
        course_id=course_id,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_moodle_assignment_files(
    assignment_id: int,
    force_refresh: bool = False,
):
    """List attachment metadata and Moodle URLs; never downloads file bytes."""
    return await get_moodle_client().get_assignment_files(
        assignment_id,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_moodle_assignment_file_content(
    assignment_id: int,
    file_url: str,
    max_characters: int = 20_000,
):
    """Extract bounded text from one exact file URL listed for a Moodle assignment."""
    return await get_moodle_client().get_assignment_file_content(
        assignment_id,
        file_url,
        max_characters=max_characters,
    )


@mcp.tool(annotations=READ)
async def vut_get_moodle_course_resources(
    course_id: int,
    force_refresh: bool = False,
):
    """List Moodle course material metadata and links; never downloads file content."""
    return await get_moodle_client().get_course_resources(
        course_id,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_schedule(date_from: date | None = None, date_to: date | None = None):
    """Get read-only personal StudIS schedule items, optionally filtered by inclusive dates."""
    return await get_studis_client().get_schedule(date_from=date_from, date_to=date_to)


@mcp.tool(annotations=READ)
async def vut_get_student_summary(force_refresh: bool = False):
    """Use for a compact student overview: courses, credits, recent grades, and top actions."""
    return await get_studis_client().get_student_summary(force_refresh=force_refresh)


@mcp.tool(annotations=WRITE)
async def vut_get_daily_briefing(
    horizon_days: int = 7,
    force_refresh: bool = False,
    include_changes: bool = True,
):
    """Use first for planning: what needs attention today/soon, recent changes, and local notes."""
    return await get_studis_client().get_daily_briefing(
        horizon_days=horizon_days,
        force_refresh=force_refresh,
        include_changes=include_changes,
    )


@mcp.tool(annotations=WRITE)
async def vut_dismiss_briefing_item(action_id: str, reason: str | None = None):
    """Use when the user asks to hide/ignore a briefing item in local memory."""
    return get_studis_client().dismiss_briefing_item(action_id, reason=reason)


@mcp.tool(annotations=WRITE)
async def vut_add_course_note(course_code: str, body: str):
    """Use when the user asks to remember a personal note for a course."""
    return get_studis_client().add_course_note(course_code, body)


@mcp.tool(annotations=READ)
async def vut_get_course_notes(course_code: str | None = None):
    """Use to recall local personal notes; optionally limit to one course code."""
    return get_studis_client().get_course_notes(course_code)


@mcp.tool(annotations=READ)
async def vut_get_pending_actions(
    course_codes: list[str] | None = None,
    horizon_days: int | None = None,
    force_refresh: bool = False,
):
    """Use for actionable tasks: open registrations, deadlines, upcoming terms, and unmet minima."""
    return await get_studis_client().get_pending_actions(
        course_codes=course_codes,
        horizon_days=horizon_days,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_assessment_dashboard(
    horizon_days: int = 30,
    include_past: bool = False,
    force_refresh: bool = False,
):
    """List read-only assessment terms across courses; use StudIS itself to register or cancel."""
    if (
        isinstance(horizon_days, bool)
        or not isinstance(horizon_days, int)
        or not 1 <= horizon_days <= 180
    ):
        raise ValueError("horizon_days must be between 1 and 180")
    if not isinstance(include_past, bool):
        raise ValueError("include_past must be a boolean")
    return await get_studis_client().get_assessment_dashboard(
        horizon_days=horizon_days,
        include_past=include_past,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=WRITE)
async def vut_get_recent_changes(
    force_refresh: bool = True,
    include_pending_actions: bool = True,
):
    """Use when the user asks what changed since the previous local snapshot."""
    return await get_studis_client().get_recent_changes(
        force_refresh=force_refresh,
        include_pending_actions=include_pending_actions,
    )


@mcp.tool(annotations=WRITE)
async def vut_get_change_notifications(
    mode: str = "fast",
    force_refresh: bool = True,
    private: bool = False,
    mark_delivered: bool = False,
):
    """Use for assistant-facing change alerts: new/changed grades, points, courses, or actions."""
    if mode not in {"fast", "deep"}:
        raise ValueError("mode must be 'fast' or 'deep'")
    return await get_studis_client().get_change_notifications(
        mode=cast(NotificationMode, mode),
        force_refresh=force_refresh,
        private=private,
        mark_delivered=mark_delivered,
    )


@mcp.tool(annotations=READ)
async def vut_get_courses(force_refresh: bool = False):
    """Use for the course list only. Prefer higher-level tools for planning or course health."""
    return await get_studis_client().get_courses(force_refresh=force_refresh)


@mcp.tool(annotations=READ)
async def vut_get_course_updates(limit: int = 100, force_refresh: bool = False):
    """List metadata and same-origin StudIS links only; never fetch announcement bodies."""
    return await get_studis_client().get_course_updates(
        limit=limit,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_grades(course_code: str | None = None, force_refresh: bool = False):
    """Use for grades/points overview. For one course, prefer vut_get_course_status."""
    client = get_studis_client()
    if course_code:
        return await client.get_course_grades(course_code, force_refresh=force_refresh)
    return await client.get_grades(force_refresh=force_refresh)


@mcp.tool(annotations=READ)
async def vut_get_course_points(course_code: str, force_refresh: bool = False):
    """Use for a narrow total-points answer. Prefer vut_get_course_status for context."""
    grades = await get_studis_client().get_course_grades(
        course_code,
        force_refresh=force_refresh,
    )
    return [course_points_payload(grade) for grade in grades]


@mcp.tool(annotations=READ)
async def vut_get_course_status(
    course_code: str,
    mode: str = "summary",
    horizon_days: int | None = 30,
    force_refresh: bool = False,
):
    """Use for 'how am I doing in X?'. Default summary is cheap; use mode=full for details."""
    if mode not in {"summary", "full"}:
        raise ValueError("mode must be 'summary' or 'full'")
    return await get_studis_client().get_course_status(
        course_code,
        mode=mode,
        horizon_days=horizon_days,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_course_assessment(course_code: str, force_refresh: bool = False):
    """Use after vut_get_course_status for detailed assessment rows or minima."""
    return await get_studis_client().get_course_assessment(
        course_code,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_assessment_message(
    course_code: str,
    item_order: int,
    entry_order: int | None = None,
    force_refresh: bool = False,
):
    """Use only when explicitly asked for a teacher assessment message/comment; may be private."""
    return await get_studis_client().get_assessment_message(
        course_code,
        item_order,
        entry_order,
        force_refresh=force_refresh,
    )


@mcp.tool(annotations=READ)
async def vut_get_course_terms(course_code: str, force_refresh: bool = False):
    """Use for detailed exam/credit term registration, capacity, timing, and earned points."""
    return await get_studis_client().get_course_terms(course_code, force_refresh=force_refresh)


@mcp.tool(annotations=READ)
async def vut_get_course_assignments(course_code: str, force_refresh: bool = False):
    """Use for assignment deadlines, registration/submission status, and submitted files."""
    return await get_studis_client().get_course_assignments(
        course_code,
        force_refresh=force_refresh,
    )


def parse_http_bind(value: str, allow_remote: bool = False) -> tuple[str, int]:
    """Parse ``HOST:PORT``; non-loopback hosts need ``allow_remote``."""
    host, _, port = value.rpartition(":")
    if not host or not port.isdigit():
        raise ValueError(f"--http must be HOST:PORT, got {value!r}")
    if host not in LOOPBACK and not allow_remote:
        raise ValueError(
            f"--http must be a loopback HOST:PORT without --allow-remote, got {value!r}"
        )
    return host.strip("[]"), int(port)


def read_token(path: str | None) -> str:
    """Read the bearer token from ``path``, or from $VUT_MCP_TOKEN when no file is given."""
    if path:
        token = Path(path).read_text().strip()
    else:
        token = os.environ.get(TOKEN_ENV, "").strip()
        if not token:
            raise ValueError(f"--http needs --token-file or ${TOKEN_ENV}")
    if not token.isascii():
        raise ValueError("the bearer token must be ASCII")
    if len(token) < 32:
        raise ValueError("the bearer token must be at least 32 characters")
    return token


def bearer_verifier(token: str) -> DebugTokenVerifier:
    return DebugTokenVerifier(validate=lambda given: hmac.compare_digest(given, token))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="vut-mcp", description="VUT Studis MCP server (stdio by default)."
    )
    parser.add_argument("--http", metavar="HOST:PORT", help="serve streamable HTTP at /mcp")
    parser.add_argument(
        "--token-file", help=f"bearer token required on every HTTP request (default: ${TOKEN_ENV})"
    )
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="allow a non-loopback --http host, e.g. 0.0.0.0 inside a container",
    )
    args = parser.parse_args(argv)
    if not args.http:
        mcp.run()
        return
    try:
        host, port = parse_http_bind(args.http, allow_remote=args.allow_remote)
        mcp.auth = bearer_verifier(read_token(args.token_file))
    except (OSError, ValueError) as e:
        parser.error(str(e))
    mcp.run(
        transport="http",
        host=host,
        port=port,
        path="/mcp",
        show_banner=False,
        stateless_http=True,
        json_response=True,
    )
