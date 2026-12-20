"""Характеризаційний тест: поведінка, зафіксована до рефакторингу.

Оновлено після кроку 4: нечислова й відсутня зарплата тепер None, а не 0
(свідома зміна поведінки, див. REFACTORING.md).
"""

from pathlib import Path

from jobradar.services.pipeline import count_by_city, load_vacancies

DATA = Path("data/vacancies.json")


def test_output_is_stable() -> None:
    rows = load_vacancies(DATA)
    assert len(rows) == 9  # 13 записів: 2 без назви, 2 дублікати
    assert rows[0].title == "python developer"
    assert rows[0].salary == 1500
    assert rows[1].salary is None  # «за домовленістю» -> None (було 0)
    assert rows[4].salary is None  # null -> None (було 0)


def test_city_stats_are_stable() -> None:
    stats = count_by_city(load_vacancies(DATA))
    assert stats == {"Київ": 2, "Львів": 2, "Одеса": 1, "Харків": 2, "Дніпро": 2}
