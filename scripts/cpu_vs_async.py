"""Де асинхронність не допомагає: чотири однакові обчислення поспіль, у потоках і в процесах."""

import asyncio
import time
from concurrent.futures import ProcessPoolExecutor


def cpu_work() -> int:
    return sum(i * i for i in range(3_000_000))


def in_sequence() -> None:
    for _ in range(4):
        cpu_work()


async def in_threads() -> None:
    await asyncio.gather(*(asyncio.to_thread(cpu_work) for _ in range(4)))


def in_processes() -> None:
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda_free, range(4)))


def lambda_free(_: int) -> int:
    return cpu_work()


if __name__ == "__main__":
    results = {}
    for label, fn in (
        ("4 обчислення поспіль", in_sequence),
        ("4 у потоках (asyncio)", lambda: asyncio.run(in_threads())),
        ("4 у процесах", in_processes),
    ):
        t0 = time.perf_counter()
        fn()
        results[label] = time.perf_counter() - t0
    base = results["4 обчислення поспіль"]
    for label, elapsed in results.items():
        ratio = "" if label.endswith("поспіль") else f"×{base / elapsed:.2f}"
        print(f"    {label:24} {elapsed:5.2f} с   {ratio}")
