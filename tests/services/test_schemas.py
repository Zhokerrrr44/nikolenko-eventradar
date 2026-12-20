from collections.abc import Iterator
from itertools import islice
from typing import Any

import pytest
from pydantic import ValidationError

from jobradar.services.pipeline import PipelineStats, parse_all
from jobradar.services.schemas import VacancyIn


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1500", 1500), (1500, 1500), ("за домовленістю", None), (None, None)],
)
def test_salary_is_parsed(raw: int | str | None, expected: int | None) -> None:
    assert VacancyIn(title="Dev", company="Acme", salary=raw).salary == expected


def test_title_is_normalized_and_alias_fills_city() -> None:
    model = VacancyIn.model_validate(
        {"title": " Python   DEV ", "company": " Acme  Ltd ", "location": "Київ"}
    )

    assert (model.title, model.company, model.city) == ("python dev", "Acme Ltd", "Київ")


def test_field_name_works_as_well_as_alias() -> None:
    assert VacancyIn.model_validate({"title": "a", "company": "b", "city": "Львів"}).city == "Львів"


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"title": "   ", "company": "Acme"}, "title"),
        ({"title": "x" * 201, "company": "Acme"}, "title"),
        ({"title": "Dev"}, "company"),
        ({"title": "Dev", "company": "Acme", "salary": "-100"}, "salary"),
        ({"title": "Dev", "company": "Acme", "salary": 0}, "salary"),
    ],
)
def test_broken_rows_are_rejected(data: dict[str, Any], field: str) -> None:
    with pytest.raises(ValidationError) as exc:
        VacancyIn.model_validate(data)

    assert exc.value.errors()[0]["loc"] == (field,)


def test_to_domain_gives_valid_vacancy() -> None:
    vacancy = VacancyIn(title="Dev", company="Acme", salary=4000).to_domain()

    assert vacancy.key == ("dev", "Acme")
    assert vacancy.is_senior_level


def test_parse_all_is_lazy(row: dict[str, Any]) -> None:
    consumed = 0

    def endless() -> Iterator[dict[str, Any]]:
        nonlocal consumed
        while True:
            consumed += 1
            yield row

    stats = PipelineStats()
    taken = list(islice(parse_all(endless(), stats), 3))

    assert len(taken) == 3
    assert consumed == 3
