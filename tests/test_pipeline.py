from itertools import islice

from jobradar.services.pipeline import PipelineStats, batched, collect, deduplicate, parse_all

ROW = {"title": "Dev", "company": "A", "salary": "100", "city": "Київ"}


def test_invalid_rows_are_counted() -> None:
    rows = [ROW, {"title": "", "company": "B", "salary": "200", "city": "Львів"}]
    stats = PipelineStats()

    result = list(parse_all(rows, stats))  # матеріалізуємо один раз

    assert len(result) == 1
    assert stats.read == 2
    assert stats.invalid == 1


def test_duplicates_are_counted() -> None:
    stats = PipelineStats()
    rows = [ROW, dict(ROW, title=" DEV "), dict(ROW, company="B")]

    unique = list(deduplicate(parse_all(rows, stats), stats))

    assert len(unique) == 2
    assert stats.duplicates == 1


def test_collect_one_pass_aggregates() -> None:
    stats = PipelineStats()
    rows = [ROW, dict(ROW, company="B", salary="300"), dict(ROW, company="C", salary="x")]

    collect(parse_all(rows, stats), stats)

    assert stats.kept == 3
    assert (stats.salary_min, stats.salary_max, stats.salary_avg) == (100, 300, 200)
    assert stats.by_city["Київ"] == 3


def test_batched_splits_tail() -> None:
    assert [len(b) for b in batched(range(7), 3)] == [3, 3, 1]


def test_pipeline_is_lazy() -> None:
    stats = PipelineStats()
    endless = iter(lambda: ROW, None)  # нескінченний потік однакових рядків

    taken = list(islice(parse_all(endless, stats), 5))

    assert len(taken) == 5
    assert stats.read == 5
