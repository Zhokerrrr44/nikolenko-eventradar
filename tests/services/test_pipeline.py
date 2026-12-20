from collections.abc import Iterator
from typing import Any

from jobradar.services.pipeline import Pipeline


class FakeSource:
    def __init__(self, rows: list[dict[str, Any]], name: str = "fake") -> None:
        self.name = name
        self._rows = rows

    def read(self) -> Iterator[dict[str, Any]]:
        yield from self._rows


ROW = {"title": "Dev", "company": "Acme", "salary": "1500", "city": "Київ"}


def test_invalid_row_is_skipped_not_raised() -> None:
    stats = Pipeline([FakeSource([ROW, {"title": "", "company": "B"}])]).run()
    assert stats.invalid == 1 and stats.kept == 1


def test_duplicates_across_sources() -> None:
    stats = Pipeline([FakeSource([ROW], "a"), FakeSource([ROW], "b")]).run()
    assert stats.duplicates == 1
    assert stats.by_source == {"a": 1}


def test_unknown_salary_is_not_an_error() -> None:
    row = dict(ROW, salary="за домовленістю")
    stats = Pipeline([FakeSource([row])]).run()
    assert stats.kept == 1 and stats.invalid == 0


def test_empty_source_gives_zero_stats() -> None:
    stats = Pipeline([FakeSource([])]).run()
    assert (stats.read, stats.kept, stats.invalid, stats.duplicates) == (0, 0, 0, 0)


def test_several_cities_are_counted() -> None:
    rows = [ROW, dict(ROW, company="B", city="Львів"), dict(ROW, company="C", city="Львів")]
    stats = Pipeline([FakeSource(rows)]).run()
    assert stats.by_city == {"Київ": 1, "Львів": 2}


def test_negative_salary_is_invalid() -> None:
    stats = Pipeline([FakeSource([dict(ROW, salary="-300")])]).run()
    assert stats.invalid == 1 and stats.kept == 0


def test_location_alias_fills_city() -> None:
    row = {"title": "Dev", "company": "Acme", "location": "Одеса"}
    stats = Pipeline([FakeSource([row])]).run()
    assert stats.by_city == {"Одеса": 1}
