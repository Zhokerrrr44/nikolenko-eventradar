import dataclasses

import pytest

from jobradar.domain.models import Vacancy


@pytest.mark.parametrize(
    ("title", "company", "salary"),
    [
        (" ", "Acme", 100),  # порожній заголовок
        ("dev", "", 100),  # порожня компанія
        ("dev", "Acme", -5),  # від'ємна зарплата
        ("dev", "Acme", 0),  # нульова зарплата
    ],
)
def test_invalid_vacancy_rejected(title: str, company: str, salary: int) -> None:
    with pytest.raises(ValueError):
        Vacancy(title, company, salary, "Київ")


def test_frozen_model_is_hashable() -> None:
    a = Vacancy("dev", "Acme", 100, "Київ")
    b = Vacancy("dev", "Acme", 100, "Київ")
    assert len({a, b}) == 1


def test_frozen_model_cannot_be_changed() -> None:
    v = Vacancy("python developer", "Acme", 4200, "Київ")
    with pytest.raises(dataclasses.FrozenInstanceError):
        v.salary = 5000  # type: ignore[misc]


def test_key_and_senior_level() -> None:
    v = Vacancy("python developer", "Acme", 4200, "Київ")
    assert v.key == ("python developer", "Acme")
    assert v.is_senior_level
