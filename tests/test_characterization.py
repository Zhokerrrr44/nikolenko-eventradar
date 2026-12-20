from legacy.loader import process


def test_legacy_output_is_stable() -> None:
    rows = process("data/vacancies.json")
    assert len(rows) == 9  # 13 записів: 2 без назви, 2 дублікати
    assert rows[0][0] == "python developer"
    assert rows[0][2] == 1500
    assert rows[1][2] == 0  # нечислова зарплата -> 0
    assert rows[4][2] == 0  # зарплата null -> 0
