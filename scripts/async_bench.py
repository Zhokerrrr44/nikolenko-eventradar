"""Прискорення асинхронного збору для ASYNC.md.

Потрібен сервер: python scripts/fake_api.py --port 8099 --total 2000 --latency 0.1 --quiet
"""

import math
import statistics
import time
from collections.abc import Callable
from typing import Any

import httpx

from jobradar.sources.api import ApiSource, make_client
from jobradar.sources.async_api import AsyncApiSource
from jobradar.sources.async_client import make_async_client

BASE = "http://127.0.0.1:8099"
LATENCY = 0.1
PAGE = 100
REPEATS = 3


def connections() -> int:
    return int(httpx.get(f"{BASE}/stats").json()["connections"])


def measure(read: Callable[[], list[dict[str, Any]]]) -> tuple[float, int, list[dict[str, Any]]]:
    times, conns, rows = [], 0, []
    for _ in range(REPEATS):
        httpx.get(f"{BASE}/reset")
        t0 = time.perf_counter()
        rows = read()
        times.append(time.perf_counter() - t0)
        conns = connections()
    return statistics.median(times), conns, rows


def sequential() -> list[dict[str, Any]]:
    with make_client(BASE) as client:
        return list(ApiSource(client, page_size=PAGE).read())


def parallel(limit: int) -> Callable[[], list[dict[str, Any]]]:
    def run() -> list[dict[str, Any]]:
        client = make_async_client(BASE, concurrency=limit)
        return list(AsyncApiSource(client, concurrency=limit, page_size=PAGE).read())

    return run


if __name__ == "__main__":
    base_time, base_conns, base_rows = measure(sequential)
    total = len(base_rows)
    pages = math.ceil(total / PAGE)
    print(f"записів: {total}, сторінок: {pages}, затримка: {LATENCY * 1000:.0f} мс")
    print(f"{'Спосіб':14} {'Час':>7} {'Прискорення':>12} {'Зʼєднань':>9} {'Збіг':>6}")
    print(f"{'послідовно':14} {base_time:6.2f}с {'—':>12} {base_conns:>9} {'—':>6}")
    rows_theory = []
    for limit in (2, 5, 10, 20):
        elapsed, conns, rows = measure(parallel(limit))
        same = "так" if rows == base_rows else "НІ"
        print(
            f"{'семафор ' + str(limit):14} {elapsed:6.2f}с {base_time / elapsed:11.1f}× {conns:>9} {same:>6}"
        )
        waves = 1 + math.ceil((pages - 1) / limit)  # перша сторінка + хвилі решти
        rows_theory.append((limit, waves, waves * LATENCY, elapsed))
    print()
    print(f"{'Семафор':8} {'Хвиль':>6} {'Теорія':>8} {'Насправді':>10} {'Накладні':>9}")
    seq_waves = pages + 1  # послідовне читання ще й просить порожню сторінку
    print(f"{'—':8} {seq_waves:>6} {seq_waves * LATENCY:7.2f}с {base_time:9.2f}с "
          f"{base_time - seq_waves * LATENCY:8.2f}с")  # fmt: skip
    for limit, waves, theory, real in rows_theory:
        print(f"{limit:<8} {waves:>6} {theory:7.2f}с {real:9.2f}с {real - theory:8.2f}с")
