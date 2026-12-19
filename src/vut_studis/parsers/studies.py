import re
from datetime import date

from selectolax.parser import HTMLParser, Node

from vut_studis.models import Study
from vut_studis.parsers.common import blank_to_none, clean_text

STUDIES_TABLE_HEADERS = {"Začátek", "Fakulta", "Program", "Specializace", "Typ", "Forma", "Aktivní"}


def parse_studies_html(html: str) -> list[Study]:
    """Parse the study selection table (`sn=vyber_studia`); checked radio = selected study."""
    tree = HTMLParser(html)
    for table in tree.css("table"):
        headers = {clean_text(header) for header in table.css("th")}
        if STUDIES_TABLE_HEADERS.issubset(headers):
            return [study for row in table.css("tr") if (study := _parse_study_row(row))]
    return []


def _parse_study_row(row: Node) -> Study | None:
    radio = row.css_first('input[name="studium_id"]')
    cells = row.css("td")
    if radio is None or len(cells) < 8:
        return None
    study_id = (radio.attributes.get("value") or "").strip()
    if not study_id.isdigit():
        return None

    program, program_name = _code_and_name(cells[3])
    specialization, specialization_name = _code_and_name(cells[4])
    return Study(
        id=study_id,
        started_on=_parse_date(clean_text(cells[1])),
        faculty=blank_to_none(clean_text(cells[2])),
        program=program,
        program_name=program_name,
        specialization=specialization,
        specialization_name=specialization_name,
        study_type=_title_or_text(cells[5]),
        form=_title_or_text(cells[6]),
        active=cells[7].css_first(".icon-checkmark-circle") is not None,
        selected="checked" in radio.attributes,
    )


def _code_and_name(cell: Node) -> tuple[str | None, str | None]:
    code = cell.css_first("b")
    link = cell.css_first("a")
    return (
        blank_to_none(clean_text(code)) if code is not None else None,
        blank_to_none(clean_text(link)) if link is not None else None,
    )


def _title_or_text(cell: Node) -> str | None:
    span = cell.css_first("[title]")
    if span is not None and span.attributes.get("title"):
        return span.attributes["title"]
    return blank_to_none(clean_text(cell))


def _parse_date(text: str) -> date | None:
    match = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    return date(year, month, day)
