"""Текстові правила предметної області."""

WHITESPACE_NOTE = "усі пробільні символи (пробіл, табуляція, перенос) вважаються роздільниками"


def normalize_title(raw: str) -> str:
    """Стискає пробіли й переводить назву в нижній регістр."""
    return " ".join(raw.split()).lower()


def is_blank(raw: str | None) -> bool:
    """Чи порожній рядок після прибирання пробілів."""
    return raw is None or not raw.strip()
