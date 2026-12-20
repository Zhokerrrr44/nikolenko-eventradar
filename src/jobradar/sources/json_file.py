"""Читання сирих записів із файлів."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any


def read_rows(path: Path) -> Iterator[dict[str, Any]]:
    """JSON-масив: для навчального обсягу файл читається цілком."""
    # Any виправданий: структура запису стане відомою після валідації (VacancyIn)
    with path.open(encoding="utf-8") as f:
        yield from json.load(f)


def read_rows_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """JSON Lines: по одному об'єкту на рядок; биті рядки пропускаються."""
    # Any виправданий: структура рядка стане відомою після валідації (VacancyIn)
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue
