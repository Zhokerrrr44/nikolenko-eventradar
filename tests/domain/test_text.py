import pytest

from jobradar.domain.parsing import extract_title, parse_salary
from jobradar.domain.text import is_blank, normalize_title


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Python Developer", "python developer"),
        ("  Python    Developer ", "python developer"),
        ("PYTHON\tDEVELOPER", "python developer"),
        ("python\ndeveloper", "python developer"),
        ("", ""),
    ],
)
def test_normalize_title(raw: str, expected: str) -> None:
    assert normalize_title(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"), [(None, True), ("", True), ("  \t", True), ("x", False)]
)
def test_is_blank(raw: str | None, expected: bool) -> None:
    assert is_blank(raw) is expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ({"title": " QA  Engineer "}, "qa engineer"),
        ({"title": "  "}, ""),
        ({"title": 5}, ""),
        ({}, ""),
    ],
)
def test_extract_title(row: dict[str, object], expected: str) -> None:
    assert extract_title(row) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1500", 1500),
        (1500, 1500),
        ("за домовленістю", None),
        (None, None),
        (0, None),
        ("-5", None),
        (True, None),
        (3.5, None),
    ],
)
def test_parse_salary(raw: object, expected: int | None) -> None:
    assert parse_salary(raw) == expected
