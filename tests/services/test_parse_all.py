from typing import Any

from jobradar.services.pipeline import PipelineStats, parse_all


def test_invalid_rows_are_counted_not_raised() -> None:
    rows: list[dict[str, Any]] = [
        {"title": "Dev", "company": "Acme", "salary": "1500", "location": "Київ"},
        {"title": "   ", "salary": "-100"},
        {"title": "QA", "company": "Beta", "salary": "за домовленістю"},
    ]
    stats = PipelineStats()

    result = list(parse_all(rows, stats))

    assert [v.title for v in result] == ["dev", "qa"]
    assert result[0].city == "Київ"  # аліас location -> city
    assert result[1].salary is None
    assert (stats.read, stats.invalid) == (3, 1)
