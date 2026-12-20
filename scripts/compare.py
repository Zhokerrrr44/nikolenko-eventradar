"""Та сама робота двома способами: ледачий конвеєр проти проміжних списків."""

import time
import tracemalloc
from pathlib import Path

from jobradar.domain.parsing import to_vacancy
from jobradar.services.pipeline import PipelineStats, collect, deduplicate, parse_all
from jobradar.sources.jsonl import JsonlSource

path = Path("data/large.jsonl")


def lazy() -> int:
    stats = PipelineStats()
    collect(deduplicate(parse_all(JsonlSource(path).read(), stats), stats), stats)
    return stats.kept


def greedy() -> int:
    rows = list(JsonlSource(path).read())  # усе в пам'яті
    parsed = [to_vacancy(r) for r in rows]
    valid = [v for v in parsed if v is not None]
    seen, unique = set(), []
    for v in valid:
        if v.key not in seen:
            seen.add(v.key)
            unique.append(v)
    return len(unique)


def no_dedup() -> int:
    """Контрольний дослід: без множини seen пам'ять мала б упасти до одиниць МБ."""
    stats = PipelineStats()
    collect(parse_all(JsonlSource(path).read(), stats), stats)
    return stats.kept


for name, fn in (
    ("генераторний конвеєр", lazy),
    ("проміжні списки", greedy),
    ("конвеєр без дедуплікації", no_dedup),
):
    tracemalloc.start()
    t0 = time.perf_counter()
    n = fn()
    elapsed = time.perf_counter() - t0
    peak = tracemalloc.get_traced_memory()[1] / 1024 / 1024
    tracemalloc.stop()
    print(f"{name:25} {n} записів {elapsed:.2f} с пік {peak:.1f} МБ")
