"""Конвеєр обробки: читання -> розбір -> дедуплікація -> агрегація.

Кожен етап — генератор; матеріалізація відбувається лише у споживача (collect).
"""

import logging
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..domain.models import Vacancy
from ..sources.json_file import read_rows, read_rows_jsonl
from ..sources.schemas import VacancyIn

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PipelineStats:
    read: int = 0
    invalid: int = 0
    duplicates: int = 0
    kept: int = 0
    by_city: Counter[str] = field(default_factory=Counter)
    salary_count: int = 0
    salary_sum: int = 0
    salary_min: int | None = None
    salary_max: int | None = None

    @property
    def salary_avg(self) -> float | None:
        if not self.salary_count:
            return None
        return self.salary_sum / self.salary_count


def read_any(path: Path) -> Iterator[dict[str, Any]]:
    """Обирає спосіб читання за розширенням файлу."""
    return read_rows_jsonl(path) if path.suffix == ".jsonl" else read_rows(path)


def parse_all(
    rows: Iterable[dict[str, Any]],
    stats: PipelineStats,
) -> Iterator[Vacancy]:
    for row in rows:
        stats.read += 1
        try:
            yield VacancyIn.model_validate(row).to_domain()
        except ValidationError as exc:
            stats.invalid += 1
            logger.debug("skip row: %s errors", exc.error_count())
            continue


def deduplicate(items: Iterable[Vacancy], stats: PipelineStats) -> Iterator[Vacancy]:
    seen: set[tuple[str, str]] = set()
    for vacancy in items:
        if vacancy.key in seen:
            stats.duplicates += 1
            continue
        seen.add(vacancy.key)
        yield vacancy


def collect(items: Iterable[Vacancy], stats: PipelineStats) -> None:
    """Споживач конвеєра: агрегати за один прохід, без збереження записів."""
    for vacancy in items:
        stats.kept += 1
        stats.by_city[vacancy.city] += 1
        salary = vacancy.salary
        if salary is None:
            continue
        stats.salary_count += 1
        stats.salary_sum += salary
        if stats.salary_min is None or salary < stats.salary_min:
            stats.salary_min = salary
        if stats.salary_max is None or salary > stats.salary_max:
            stats.salary_max = salary


def batched[T](items: Iterable[T], size: int) -> Iterator[tuple[T, ...]]:
    iterator = iter(items)
    while batch := tuple(islice(iterator, size)):
        yield batch


def build_pipeline(path: Path, stats: PipelineStats) -> Iterator[Vacancy]:
    """Збирає ледачий ланцюжок етапів; жодного байта ще не прочитано."""
    return deduplicate(parse_all(read_any(path), stats), stats)


def run(path: Path) -> PipelineStats:
    stats = PipelineStats()
    collect(build_pipeline(path, stats), stats)
    return stats


def count_by_city(items: Iterable[Vacancy]) -> Counter[str]:
    return Counter(vacancy.city for vacancy in items)


def load_vacancies(path: Path) -> list[Vacancy]:
    """Матеріалізує результат свідомо: його використовують двічі."""
    return list(build_pipeline(path, PipelineStats()))
