"""Характеризаційний тест: поведінка, зафіксована до рефакторингу.

Нечислова й відсутня зарплата — None, а не 0 (свідома зміна, див. REFACTORING.md).
"""

from collections import Counter
from pathlib import Path

from jobradar.services.pipeline import Pipeline, PipelineStats
from jobradar.sources.json_array import JsonArraySource

DATA = Path("data/vacancies.json")


def test_output_is_stable() -> None:
    rows = list(Pipeline([JsonArraySource(DATA)]).stream(PipelineStats()))
    assert len(rows) == 9  # 13 записів: 2 без назви, 2 дублікати
    assert rows[0].title == "python developer"
    assert rows[0].salary == 1500
    assert rows[1].salary is None  # «за домовленістю» -> None (було 0)
    assert rows[4].salary is None  # null -> None (було 0)


def test_city_stats_are_stable() -> None:
    stats = Pipeline([JsonArraySource(DATA)]).run()
    assert stats.by_city == Counter({"Київ": 2, "Львів": 2, "Одеса": 1, "Харків": 2, "Дніпро": 2})
