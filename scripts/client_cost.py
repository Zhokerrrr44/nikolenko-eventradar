"""Ціна клієнта: 200 запитів одним httpx.Client проти нового клієнта на кожен запит."""

import time

import httpx

BASE = "http://127.0.0.1:8099"
N = 200


def connections() -> dict[str, object]:
    data: dict[str, object] = httpx.get(f"{BASE}/stats").json()
    return data


def one_client() -> None:
    with httpx.Client(base_url=BASE) as client:
        for _ in range(N):
            client.get("/vacancies", params={"page": 1, "per_page": 1})


def new_client_each_time() -> None:
    for _ in range(N):
        with httpx.Client(base_url=BASE) as client:
            client.get("/vacancies", params={"page": 1, "per_page": 1})


if __name__ == "__main__":
    for label, fn in (("один клієнт", one_client), ("новий клієнт щоразу", new_client_each_time)):
        httpx.get(f"{BASE}/reset")
        t0 = time.perf_counter()
        fn()
        elapsed = time.perf_counter() - t0
        print(f"{label:22} {elapsed:5.2f} с  /stats: {connections()}")

    t0 = time.perf_counter()
    for _ in range(20):
        httpx.Client().close()
    print(f"створення httpx.Client: {(time.perf_counter() - t0) / 20 * 1000:.1f} мс")
