from pathlib import Path

from jobradar.services.pipeline import load_vacancies
from legacy.loader import process

DATA = Path("data/vacancies.json")


def test_legacy_output_is_stable() -> None:
    rows = process(str(DATA))
    assert len(rows) == 9  # 13 записів: 2 без назви, 2 дублікати
    assert rows[0][0] == "python developer"
    assert rows[0][2] == 1500
    assert rows[1][2] == 0  # нечислова зарплата -> 0
    assert rows[4][2] == 0  # зарплата null -> 0


def test_new_pipeline_matches_legacy() -> None:
    """Те саме, що й legacy, з однією свідомою зміною: невідома зарплата — None, а не 0."""
    legacy = process(str(DATA))
    new = load_vacancies(DATA)
    assert [(v.title, v.company, v.salary or 0, v.city) for v in new] == [tuple(r) for r in legacy]
    assert new[1].salary is None
