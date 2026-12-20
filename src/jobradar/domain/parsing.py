"""Розбір сирого запису вакансії: чисті функції без файлів і виводу."""

from .models import Vacancy
from .text import is_blank, normalize_title


def extract_title(row: dict[str, object]) -> str:
    """Повертає нормалізовану назву вакансії або порожній рядок, якщо назви немає."""
    raw = row.get("title")
    if not isinstance(raw, str) or is_blank(raw):
        return ""
    return normalize_title(raw)


def parse_salary(raw: object) -> int | None:
    try:
        return int(raw)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None


def to_vacancy(row: dict) -> Vacancy | None:
    title = extract_title(row)
    if not title:
        return None
    return Vacancy(
        title=title,
        company=row.get("company", ""),
        salary=parse_salary(row.get("salary")),
        city=row.get("city", ""),
    )
