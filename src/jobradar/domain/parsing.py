"""Розбір сирого запису вакансії."""

from .text import is_blank, normalize_title


def extract_title(row: dict[str, object]) -> str:
    """Повертає нормалізовану назву вакансії або порожній рядок, якщо назви немає."""
    raw = row.get("title")
    if not isinstance(raw, str) or is_blank(raw):
        return ""
    return normalize_title(raw)
