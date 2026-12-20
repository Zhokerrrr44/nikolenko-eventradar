"""Сценарії для API.md: скільки запитів і часу коштує кожна ситуація.

Потрібен запущений підставний сервер: python scripts/fake_api.py --port 8099
"""

import time
from collections.abc import Callable

import httpx

from jobradar.errors import SourceError
from jobradar.sources.api import ApiSource, make_client
from jobradar.sources.http_client import RetryPolicy, get_with_retries

BASE = "http://127.0.0.1:8099"
POLICY = RetryPolicy(attempts=4, backoff_base=0.5, jitter=0.1)


def stats() -> int:
    return int(httpx.get(f"{BASE}/stats").json()["requests"])


def reset() -> None:
    httpx.get(f"{BASE}/reset")


def scenario(label: str, action: Callable[[], str]) -> None:
    reset()
    t0 = time.perf_counter()
    try:
        result = action()
    except SourceError as exc:
        cause = type(exc.__cause__).__name__ if exc.__cause__ else "—"
        result = f"SourceError ({exc}) ← {cause}"
    elapsed = time.perf_counter() - t0
    print(f"{label:34} запитів: {stats():2}  час: {elapsed:5.2f} с  {result}")


def all_pages() -> str:
    with make_client(BASE) as client:
        rows = list(ApiSource(client, policy=POLICY).read())
    return f"{len(rows)} записів"


def single(
    path: str, policy: RetryPolicy = POLICY, read_timeout: float = 10.0
) -> Callable[[], str]:
    def run() -> str:
        timeout = httpx.Timeout(connect=3.0, read=read_timeout, write=10.0, pool=3.0)
        with httpx.Client(base_url=BASE, timeout=timeout) as client:
            response = get_with_retries(client, path, policy)
            response.json()
        return f"HTTP {response.status_code}"

    return run


def broken() -> str:
    with make_client(BASE) as client:
        list(ApiSource(client, policy=POLICY, path="/broken").read())
    return "?"


if __name__ == "__main__":
    scenario("250 вакансій, сторінки по 100", all_pages)
    scenario("500, 500, потім 200", single("/flaky"))
    scenario("429 з Retry-After: 1", single("/throttled"))
    scenario("404", single("/missing"))
    scenario(
        "читання довше за таймаут (2 с)",
        single("/slow", RetryPolicy(attempts=2, backoff_base=0.5, jitter=0.1), read_timeout=2.0),
    )
    scenario("200 з битим JSON", broken)
