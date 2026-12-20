"""Джерело JSON-масиву: для невеликих файлів, читається цілком."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any


class JsonArraySource:
    name = "json"

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> Iterator[dict[str, Any]]:
        # Any виправданий: структура запису стане відомою після валідації (VacancyIn)
        with self._path.open(encoding="utf-8") as f:
            yield from json.load(f)
