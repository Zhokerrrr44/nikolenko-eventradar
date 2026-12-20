"""Текстові правила предметної області."""


def normalize_title(raw: str) -> str:
    return " ".join(raw.split()).lower()
