import re
from collections.abc import Iterator
from datetime import date

from selectolax.parser import HTMLParser, Node

from vut_studis.models import CompletionType, CourseLanguage, CourseType, Grade, GradeValue
from vut_studis.parsers.common import (
    blank_to_none,
    clean_text,
    parse_float,
    parse_int,
)

GRADE_TABLE_HEADERS = {
    "Zkr.",
    "Název předmětu",
    "Jazyk",
    "Typ",
    "Kr.",
    "VSP",
    "Uk.",
    "eL.",
    "Zápočet",
    "Body",
    "Známka",
    "Termín",
    "Absl.",
}


def parse_grades_html(html: str) -> list[Grade]:
    return [
        _parse_grade_row(cells, academic_year=academic_year, semester=semester)
        for academic_year, semester, row in iter_grade_rows(html)
        if (cells := [clean_text(cell) for cell in row.css("td")])
    ]


def iter_grade_rows(html: str) -> Iterator[tuple[str | None, str | None, Node]]:
    """Yield (academic year, semester, row) for every course row of the electronic index.

    Headings and tables are walked in document order; `tree.css("h2, h3, table")` groups matches
    by selector, which would label every row with the last heading of the page.
    """
    tree = HTMLParser(html)
    root = tree.body or tree.root
    if root is None:
        return
    academic_year: str | None = None
    semester: str | None = None

    for node in root.traverse():
        if node.tag in {"h2", "h3"}:
            text = clean_text(node)
            semester = (_parse_semester(text) if node.tag == "h3" else None) or semester
            academic_year = _parse_academic_year(text) or academic_year
        elif node.tag == "table" and _is_grade_table(node):
            for row in node.css("tr"):
                if len(row.css("td")) == 13:
                    yield academic_year, semester, row


def _is_grade_table(table: Node) -> bool:
    headers = {clean_text(header) for header in table.css("th")}
    return GRADE_TABLE_HEADERS.issubset(headers)


def _parse_grade_row(
    cells: list[str],
    *,
    academic_year: str | None,
    semester: str | None,
) -> Grade:
    credit_awarded, credit_awarded_on = _parse_status_date(cells[8])
    grade, grade_awarded_on = _parse_grade(cells[10])
    return Grade(
        course_code=blank_to_none(cells[0]),
        course_name=cells[1],
        language=_parse_enum(CourseLanguage, cells[2]),
        course_type=_parse_enum(CourseType, cells[3]),
        credits=parse_float(cells[4]),
        in_study_plan=_parse_bool(cells[5]),
        completion=_parse_enum(CompletionType, cells[6]),
        elearning=_parse_bool(cells[7]),
        credit_awarded=credit_awarded,
        credit_awarded_on=credit_awarded_on,
        points=parse_float(cells[9]),
        grade=grade,
        grade_awarded_on=grade_awarded_on,
        exam_term=parse_int(cells[11]),
        absolved=_parse_bool(cells[12]),
        academic_year=academic_year,
        semester=semester,
    )


def _parse_academic_year(text: str) -> str | None:
    match = re.search(r"Akademický rok:\s*(\d{4}/\d{4})", text)
    if match:
        return match.group(1)
    return None


def _parse_semester(text: str) -> str | None:
    if "Zimní semestr" in text:
        return text
    if "Letní semestr" in text:
        return text
    return None


def _parse_bool(text: str) -> bool | None:
    value = blank_to_none(text)
    if value is None:
        return None

    normalized = value.casefold()
    if normalized in {"ano", "udělen"}:
        return True
    if normalized == "ne":
        return False
    return None


def _parse_grade(text: str) -> tuple[GradeValue | None, date | None]:
    value = blank_to_none(text)
    if value is None:
        return None, None

    match = re.fullmatch(r"(.+?)\((\d{2})\.(\d{2})\.(\d{4})\)", value)
    if not match:
        return _parse_enum(GradeValue, value), None

    grade, day, month, year = match.groups()
    return _parse_enum(GradeValue, grade), date(int(year), int(month), int(day))


def _parse_status_date(text: str) -> tuple[bool | None, date | None]:
    value = blank_to_none(text)
    if value is None:
        return None, None

    match = re.fullmatch(r"(.+?)\((\d{2})\.(\d{2})\.(\d{4})\)", value)
    if not match:
        return _parse_bool(value), None

    status, day, month, year = match.groups()
    return _parse_bool(status), date(int(year), int(month), int(day))


def _parse_enum[T: str](enum_type: type[T], text: str) -> T | None:
    value = blank_to_none(text)
    if value is None:
        return None

    try:
        return enum_type(value)
    except ValueError:
        return None
