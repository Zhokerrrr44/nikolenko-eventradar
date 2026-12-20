import dataclasses

import pytest

from jobradar.domain.models import Vacancy


def make(**overrides: object) -> Vacancy:
    """Будує валідну вакансію, замінюючи лише потрібні поля."""
    data: dict[str, object] = {
        "title": "python developer",
        "company": "Acme",
        "salary": 1500,
        "city": "Київ",
    }
    data.update(overrides)
    return Vacancy(**data)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"title": ""}, "title must not be empty"),
        ({"title": "   "}, "title must not be empty"),
        ({"company": ""}, "company must not be empty"),
        ({"salary": 0}, "salary must be positive"),
        ({"salary": -100}, "salary must be positive"),
    ],
)
def test_invalid_vacancy_is_rejected(overrides: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make(**overrides)


def test_unknown_salary_is_allowed() -> None:
    assert make(salary=None).salary is None


def test_key_is_title_and_company() -> None:
    assert make().key == ("python developer", "Acme")


def test_model_is_frozen() -> None:
    vacancy = make()

    with pytest.raises(dataclasses.FrozenInstanceError):
        vacancy.salary = 5000  # type: ignore[misc]


def test_equal_vacancies_merge_in_set() -> None:
    assert len({make(), make()}) == 1
    assert len({make(), make(company="Beta")}) == 2


@pytest.mark.parametrize(
    ("salary", "expected"),
    [(None, False), (1500, False), (2999, False), (3000, True), (9000, True)],
)
def test_is_senior_level(salary: int | None, expected: bool) -> None:
    assert make(salary=salary).is_senior_level is expected


@pytest.mark.parametrize(
    ("salary", "band"),
    [
        (None, "unknown"),
        (500, "junior"),
        (1499, "junior"),
        (1500, "middle"),
        (2999, "middle"),
        (3000, "senior"),
        (9000, "senior"),
    ],
)
def test_salary_band(salary: int | None, band: str) -> None:
    assert make(salary=salary).salary_band == band
