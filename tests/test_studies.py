from datetime import date
from pathlib import Path

import pytest

from vut_studis.client import StudisClient, _find_course_detail_path
from vut_studis.config import Settings
from vut_studis.constants import (
    ELECTRONIC_INDEX_PATH,
    STUDY_SELECTION_PATH,
    STUDY_SELECTION_PATH_SELECT,
)
from vut_studis.errors import StudisParseError
from vut_studis.parsers.grades import parse_grades_html
from vut_studis.parsers.studies import parse_studies_html

FIXTURES = Path(__file__).parent / "fixtures"
SELECTION_HTML = (FIXTURES / "studis_study_selection.html").read_text()
INDEX_HTML = (FIXTURES / "studis_electronic_index_multi_year.html").read_text()


def _client() -> StudisClient:
    return StudisClient(
        Settings(
            VUT_BASE_URL="https://www.vut.cz",
            VUT_USERNAME="test-user",
            VUT_SESSION_COOKIE="test-session",
            VUT_CACHE_DISABLED=True,
        )
    )


def _selection_html(selected: str) -> str:
    """The fixture with the radio of `selected` checked."""
    html = SELECTION_HTML.replace(" checked />", " />")
    return html.replace(f'value="{selected}" class="custom-control-input" />',
                        f'value="{selected}" class="custom-control-input" checked />')


def test_parse_studies_html_lists_all_studies_with_selection() -> None:
    studies = parse_studies_html(SELECTION_HTML)

    assert [study.id for study in studies] == ["100002", "100001"]
    master, bachelor = studies
    assert master.program == "MPRG"
    assert master.program_name == "Master Programme"
    assert master.specialization == "SPEC"
    assert master.study_type == "magisterský navazující"
    assert master.started_on == date(2030, 7, 1)
    assert master.active is True
    assert master.selected is True
    assert bachelor.program == "BPRG"
    assert bachelor.specialization is None
    assert bachelor.study_type == "bakalářský"
    assert bachelor.form == "prezenční studium"
    assert bachelor.active is False
    assert bachelor.selected is False


def test_parse_grades_html_labels_each_row_with_its_own_year() -> None:
    grades = parse_grades_html(INDEX_HTML)

    assert [(g.course_code, g.academic_year) for g in grades] == [
        ("AAA", "2031/2032"),
        ("TVX", "2031/2032"),
        ("BBB", "2031/2032"),
        ("CCC", "2030/2031"),
        ("TVX", "2030/2031"),
        ("DDD", "2030/2031"),
        ("EEE", "2029/2030"),
    ]
    assert grades[2].semester.startswith("Letní semestr, 2. ročník")
    assert grades[3].semester.startswith("Zimní semestr, 1. ročník")
    assert grades[-1].semester == "Letní semestr"


def test_find_course_detail_path_picks_row_of_requested_year() -> None:
    newest = _find_course_detail_path(INDEX_HTML, "tvx")
    assert newest == "/studis/student.phtml?sn=predmet_detail&apid=4"
    assert (
        _find_course_detail_path(INDEX_HTML, "TVX", "2030/2031")
        == "/studis/student.phtml?sn=predmet_detail&apid=2"
    )


@pytest.mark.asyncio
async def test_selected_study_switches_and_restores_selection(monkeypatch) -> None:
    client = _client()
    state = {"selected": "100002"}
    requests: list[str] = []

    async def fake_get_html(path: str) -> str:
        requests.append(path)
        if path.startswith(STUDY_SELECTION_PATH_SELECT):
            state["selected"] = path.removeprefix(STUDY_SELECTION_PATH_SELECT)
            return _selection_html(state["selected"])
        if path == STUDY_SELECTION_PATH:
            return _selection_html(state["selected"])
        assert path == ELECTRONIC_INDEX_PATH
        return INDEX_HTML if state["selected"] == "100001" else "<html></html>"

    monkeypatch.setattr(client, "_get_html", fake_get_html)

    async with client.selected_study("100001") as study:
        assert study.program == "BPRG"
        assert len(await client.get_grades(force_refresh=True)) == 7

    assert state["selected"] == "100002"
    assert requests[-1] == f"{STUDY_SELECTION_PATH_SELECT}100002"


@pytest.mark.asyncio
async def test_selected_study_restores_and_raises_when_selection_was_lost(monkeypatch) -> None:
    client = _client()
    state = {"selected": "100002"}

    async def fake_get_html(path: str) -> str:
        if path.startswith(STUDY_SELECTION_PATH_SELECT):
            state["selected"] = path.removeprefix(STUDY_SELECTION_PATH_SELECT)
        return _selection_html(state["selected"])

    monkeypatch.setattr(client, "_get_html", fake_get_html)

    with pytest.raises(StudisParseError):
        async with client.selected_study("100001"):
            state["selected"] = "100002"  # e.g. a re-login reset the selection

    assert state["selected"] == "100002"


@pytest.mark.asyncio
async def test_selected_study_of_already_selected_study_makes_no_switch(monkeypatch) -> None:
    client = _client()
    requests: list[str] = []

    async def fake_get_html(path: str) -> str:
        requests.append(path)
        return SELECTION_HTML

    monkeypatch.setattr(client, "_get_html", fake_get_html)

    async with client.selected_study("100002"):
        pass

    assert requests == [STUDY_SELECTION_PATH]
