"""Розбір сирого запису вакансії: чисті функції без файлів і виводу."""

from typing import Any

from .models import Vacancy
from .text import is_blank, normalize_title


def extract_title(row: dict[str, Any]) -> str:
    """Повертає нормалізовану назву вакансії або порожній рядок, якщо назви немає."""
    raw = row.get("title")
    if not isinstance(raw, str) or is_blank(raw):
        return ""
    return normalize_title(raw)


def parse_salary(raw: object) -> int | None:
    """Ціле додатне число або None, якщо зарплата невідома."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    if isinstance(raw, str):
        try:
            value = int(raw)
        except ValueError:
            return None
        return value if value > 0 else None
    return None


def to_vacancy(row: dict[str, Any]) -> Vacancy | None:
    """Спрощений розбір без pydantic (використовується в порівняльному замірі)."""
    title = extract_title(row)
    company = row.get("company")
    if not title or not isinstance(company, str) or is_blank(company):
        return None
    city = row.get("city")
    return Vacancy(
        title=title,
        company=" ".join(company.split()),
        salary=parse_salary(row.get("salary")),
        city=city if isinstance(city, str) else "",
    )
