from collections.abc import Iterable
from typing import Any

from jobradar.domain.models import Vacancy

from jobradar.services.pipeline import Pipeline
from tests.conftest import FakeSource


def test_invalid_row_is_skipped_not_raised(row: dict[str, Any]) -> None:
    stats = Pipeline([FakeSource([row, {"title": "", "company": "B"}])]).run()

    assert stats.invalid == 1 and stats.kept == 1


def test_duplicates_across_sources(row: dict[str, Any]) -> None:
    sources = [FakeSource([row], "a"), FakeSource([row], "b")]

    stats = Pipeline(sources).run()

    assert stats.duplicates == 1
    assert stats.by_source == {"a": 1}


def test_reference_rows_give_known_numbers(rows: list[dict[str, Any]]) -> None:
    stats = Pipeline([FakeSource(rows)]).run()

    assert (stats.read, stats.invalid, stats.duplicates, stats.kept) == (4, 1, 1, 2)


def test_unknown_salary_is_not_an_error(row: dict[str, Any]) -> None:
    stats = Pipeline([FakeSource([dict(row, salary="за домовленістю")])]).run()

    assert stats.kept == 1 and stats.invalid == 0
    assert stats.salary_avg is None


def test_empty_source_gives_zero_stats() -> None:
    stats = Pipeline([FakeSource([])]).run()

    assert (stats.read, stats.kept, stats.invalid, stats.duplicates) == (0, 0, 0, 0)


def test_several_cities_are_counted(row: dict[str, Any]) -> None:
    data = [row, dict(row, company="B", city="Львів"), dict(row, company="C", city="Львів")]

    stats = Pipeline([FakeSource(data)]).run()

    assert stats.by_city == {"Київ": 1, "Львів": 2}


def test_negative_salary_is_invalid(row: dict[str, Any]) -> None:
    stats = Pipeline([FakeSource([dict(row, salary="-300")])]).run()

    assert stats.invalid == 1 and stats.kept == 0


def test_location_alias_fills_city() -> None:
    data = [{"title": "Dev", "company": "Acme", "location": "Одеса"}]

    stats = Pipeline([FakeSource(data)]).run()

    assert stats.by_city == {"Одеса": 1}


def test_salary_aggregates(row: dict[str, Any]) -> None:
    data = [row, dict(row, company="B", salary="3500")]

    stats = Pipeline([FakeSource(data)]).run()

    assert (stats.salary_min, stats.salary_max, stats.salary_avg) == (1500, 3500, 2500)


class FakeRepository:
    """Підставне сховище: запам'ятовує записане, дублікатів не пише."""

    def __init__(self) -> None:
        self.saved: dict[tuple[str, str], Vacancy] = {}

    def add_many(self, vacancies: Iterable[Vacancy]) -> int:
        before = len(self.saved)
        for vacancy in vacancies:
            self.saved.setdefault(vacancy.key, vacancy)
        return len(self.saved) - before


def test_run_into_writes_unique_vacancies(rows: list[dict[str, Any]]) -> None:
    repo = FakeRepository()

    stats = Pipeline([FakeSource(rows)]).run_into(repo)  # type: ignore[arg-type]

    assert (stats.kept, stats.written) == (2, 2)
    assert Pipeline([FakeSource(rows)]).run_into(repo).written == 0  # type: ignore[arg-type]
