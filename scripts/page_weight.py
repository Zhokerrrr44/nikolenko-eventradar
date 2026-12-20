"""Скільки важить сторінка API при різних limit (потрібен запущений uvicorn)."""

import statistics
import time

import httpx

BASE = "http://127.0.0.1:8000"

with httpx.Client(base_url=BASE) as client:
    for limit in (20, 100):
        samples, size = [], 0
        for _ in range(50):
            t0 = time.perf_counter()
            response = client.get("/vacancies", params={"limit": limit})
            samples.append((time.perf_counter() - t0) * 1000)
            size = len(response.content)
        print(
            f"limit={limit:3}: {size:6} байт, {size / limit:5.0f} байт/запис, "
            f"медіана {statistics.median(samples):5.2f} мс"
        )
