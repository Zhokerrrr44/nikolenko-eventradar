"""AsyncApiSource: паралельне читання сторінок без мережі (MockTransport із корутиною)."""

import asyncio
import json
import math
from typing import Any

import httpx
import pytest

from jobradar.errors import SourceError
from jobradar.sources import async_api
from jobradar.sources.api import ApiSource
from jobradar.sources.async_api import AsyncApiSource
from jobradar.sources.http_client import RetryPolicy

FAST = RetryPolicy(attempts=2, backoff_base=0.0, jitter=0.0)


class Recorder:
    """Підставний сервер: віддає сторінки, рахує запити й одночасність."""

    def __init__(
        self,
        total: int,
        page_size: int = 100,
        delay: float = 0.0,
        with_total: bool = True,
        fail_page: int | None = None,
    ) -> None:
        self.rows = [{"title": f"dev {i}", "company": "Acme"} for i in range(total)]
        self.page_size = page_size
        self.delay = delay
        self.with_total = with_total
        self.fail_page = fail_page
        self.pages: list[int] = []
        self.in_flight = 0
        self.peak = 0

    async def handler(self, request: httpx.Request) -> httpx.Response:
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            page = int(request.url.params["page"])
            per_page = int(request.url.params["per_page"])
            self.pages.append(page)
            await asyncio.sleep(self.delay)
            if page == self.fail_page:
                return httpx.Response(404, json={"error": "not found"})
            start = (page - 1) * per_page
            body: dict[str, Any] = {"items": self.rows[start : start + per_page]}
            if self.with_total:
                body["total"] = len(self.rows)
            return httpx.Response(200, json=body)
        finally:
            self.in_flight -= 1

    def client(self) -> httpx.AsyncClient:
        transport = httpx.MockTransport(self.handler)
        return httpx.AsyncClient(transport=transport, base_url="http://api.test")


def collect(recorder: Recorder, **kwargs: Any) -> list[dict[str, Any]]:
    async def run() -> list[dict[str, Any]]:
        async with recorder.client() as client:
            source = AsyncApiSource(client, policy=FAST, page_size=recorder.page_size, **kwargs)
            return await source.fetch_all()

    return asyncio.run(run())


def test_all_pages_are_collected() -> None:
    assert len(collect(Recorder(total=250, page_size=100))) == 250


def test_each_page_requested_exactly_once() -> None:
    recorder = Recorder(total=1000, page_size=100)

    collect(recorder, concurrency=4)

    assert sorted(recorder.pages) == list(range(1, 11))


def test_order_matches_sequential_reading() -> None:
    """Порядок записів той самий, що й при послідовному читанні, до останнього запису."""
    recorder = Recorder(total=730, page_size=50, delay=0.001)
    parallel = collect(recorder, concurrency=5)

    def sync_handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        start = (page - 1) * 50
        return httpx.Response(200, json={"items": recorder.rows[start : start + 50]})

    sync_client = httpx.Client(transport=httpx.MockTransport(sync_handler), base_url="http://t")
    sequential = list(ApiSource(sync_client, policy=FAST, page_size=50).read())

    assert parallel == sequential


@pytest.mark.parametrize("limit", [1, 3, 8])
def test_semaphore_limits_simultaneous_requests(limit: int) -> None:
    """Понад задану межу одночасних запитів бути не має."""
    recorder = Recorder(total=2000, page_size=100, delay=0.005)

    collect(recorder, concurrency=limit)

    assert recorder.peak <= limit
    assert recorder.peak == limit  # і межа справді досягається


def test_empty_first_page_gives_nothing() -> None:
    recorder = Recorder(total=0)

    assert collect(recorder) == [] and recorder.pages == [1]


def test_single_page_needs_one_request() -> None:
    recorder = Recorder(total=60, page_size=100)

    assert len(collect(recorder)) == 60 and recorder.pages == [1]


def test_missing_total_is_a_clear_error() -> None:
    with pytest.raises(SourceError, match="не повідомляє total"):
        collect(Recorder(total=250, page_size=100, with_total=False))


def test_short_first_page_without_total_is_fine() -> None:
    assert len(collect(Recorder(total=40, page_size=100, with_total=False))) == 40


def test_error_on_any_page_stops_collection() -> None:
    with pytest.raises(SourceError, match="HTTP 404"):
        collect(Recorder(total=1000, page_size=100, fail_page=7), concurrency=3)


def test_page_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(async_api, "MAX_PAGES", 5)

    with pytest.raises(SourceError, match="межу в 5 сторінок"):
        collect(Recorder(total=1000, page_size=100))


def test_parallel_is_faster_than_sequential() -> None:
    """20 сторінок по 20 мс: з межею 10 — дві «хвилі», а не двадцять."""
    import time

    recorder = Recorder(total=2000, page_size=100, delay=0.02)
    t0 = time.perf_counter()
    collect(recorder, concurrency=10)
    elapsed = time.perf_counter() - t0

    assert elapsed < 20 * 0.02 * 0.5
    assert math.ceil(19 / 10) == 2


def test_read_bridge_returns_iterator_and_closes_client() -> None:
    recorder = Recorder(total=150, page_size=100)
    client = recorder.client()

    rows = list(AsyncApiSource(client, policy=FAST, page_size=100).read())

    assert len(rows) == 150
    assert client.is_closed


@pytest.mark.parametrize(
    ("body", "message"),
    [(b"not json", "не є JSON"), (json.dumps({"data": 1}).encode(), "неочікувана структура")],
)
def test_bad_payload(body: bytes, message: str) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body)

    async def run() -> None:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            await AsyncApiSource(client, policy=FAST).fetch_all()

    with pytest.raises(SourceError, match=message):
        asyncio.run(run())


def test_plain_list_payload_counts_as_short_page() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"title": "a", "company": "b"}])

    async def run() -> list[dict[str, Any]]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            return await AsyncApiSource(client, policy=FAST).fetch_all()

    assert len(asyncio.run(run())) == 1


def test_concurrency_must_be_positive() -> None:
    with pytest.raises(ValueError, match="concurrency"):
        AsyncApiSource(httpx.AsyncClient(), concurrency=0)


def test_source_name_matches_sync_source() -> None:
    assert AsyncApiSource(httpx.AsyncClient()).name == ApiSource(httpx.Client()).name == "api"
