"""Конвеєр обробки: джерела -> розбір -> дедуплікація -> агрегація.

Сервіс залежить лише від протоколу Source; конкретні джерела передає композиційний корінь.
"""

import logging
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import islice
from typing import Any

from pydantic import ValidationError

from ..domain.models import Vacancy
from .ports import Source, VacancyRepository
from .schemas import VacancyIn

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PipelineStats:
    read: int = 0
    invalid: int = 0
    duplicates: int = 0
    kept: int = 0
    written: int = 0
    by_source: Counter[str] = field(default_factory=Counter)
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
            logger.debug("skip row: %d validation errors", exc.error_count())
            continue


def deduplicate(items: Iterable[Vacancy], stats: PipelineStats) -> Iterator[Vacancy]:
    seen: set[tuple[str, str]] = set()
    for vacancy in items:
        if vacancy.key in seen:
            stats.duplicates += 1
            continue
        seen.add(vacancy.key)
        yield vacancy


def tally(items: Iterable[Vacancy], stats: PipelineStats) -> Iterator[Vacancy]:
    """Рахує агрегати на льоту й передає вакансії далі (наприклад, у сховище)."""
    for vacancy in items:
        account(vacancy, stats)
        yield vacancy


def collect(items: Iterable[Vacancy], stats: PipelineStats) -> None:
    """Споживач конвеєра: агрегати за один прохід, без збереження записів."""
    for vacancy in items:
        account(vacancy, stats)


def account(vacancy: Vacancy, stats: PipelineStats) -> None:
    """Додає одну вакансію до агрегатів."""
    stats.kept += 1
    stats.by_city[vacancy.city] += 1
    salary = vacancy.salary
    if salary is None:
        return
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


class Pipeline:
    def __init__(self, sources: Sequence[Source]) -> None:
        self._sources = sources

    def stream(self, stats: PipelineStats) -> Iterator[Vacancy]:
        """Ледачий потік унікальних вакансій з усіх джерел."""
        seen: set[tuple[str, str]] = set()  # спільна для всіх джерел
        for source in self._sources:
            for vacancy in parse_all(source.read(), stats):
                if vacancy.key in seen:
                    stats.duplicates += 1
                    continue
                seen.add(vacancy.key)
                stats.by_source[source.name] += 1
                yield vacancy

    def run(self) -> PipelineStats:
        stats = PipelineStats()
        logger.info("start processing %d source(s)", len(self._sources))
        collect(self.stream(stats), stats)
        logger.info(
            "done: kept %d, invalid %d, duplicates %d",
            stats.kept,
            stats.invalid,
            stats.duplicates,
        )
        if stats.invalid:
            logger.warning("skipped %d invalid rows", stats.invalid)
        return stats

    def run_into(self, repository: VacancyRepository) -> PipelineStats:
        """Веде потік вакансій одразу у сховище; у пам'яті — лише одна пачка."""
        stats = PipelineStats()
        logger.info("start processing %d source(s) into storage", len(self._sources))
        stats.written = repository.add_many(tally(self.stream(stats), stats))
        logger.info(
            "done: kept %d, invalid %d, duplicates %d, written %d",
            stats.kept,
            stats.invalid,
            stats.duplicates,
            stats.written,
        )
        if stats.invalid:
            logger.warning("skipped %d invalid rows", stats.invalid)
        return stats
