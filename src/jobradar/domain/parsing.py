"""Розбір сирого запису вакансії."""

from .text import normalize_title


def extract_title(row: dict[str, object]) -> str:
    """Повертає нормалізовану назву вакансії із сирого запису."""
    raw = row.get("title")
    return normalize_title(raw) if isinstance(raw, str) else ""
