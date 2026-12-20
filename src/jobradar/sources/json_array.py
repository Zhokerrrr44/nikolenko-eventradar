"""Джерело JSON-масиву: для невеликих файлів, читається цілком."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..errors import SourceError


class JsonArraySource:
    name = "json"

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> Iterator[dict[str, Any]]:
        try:
            handle = self._path.open(encoding="utf-8")
        except OSError as exc:
            raise SourceError(f"cannot open {self._path}") from exc
        with handle as f:
            try:
                payload = json.load(f)
            except json.JSONDecodeError as exc:
                raise SourceError(f"{self._path}: not a valid JSON document") from exc
        if not isinstance(payload, list):
            raise SourceError(f"{self._path}: expected a JSON array")
        # Any виправданий: структура запису стане відомою після валідації (VacancyIn)
        yield from payload
