"""Асинхронний клієнт: ті самі правила повторів, без мережі й без справжніх пауз."""

import asyncio

import httpx
import pytest

from jobradar.errors import SourceError
from jobradar.sources import async_client, http_client
from jobradar.sources.async_client import aget_with_retries, make_async_client
from jobradar.sources.http_client import RETRYABLE_STATUS, RetryPolicy

Item = httpx.Response | Exception
NO_JITTER = RetryPolicy(attempts=4, backoff_base=0.5, backoff_max=8.0, jitter=0.0)


def client_returning(*responses: Item) -> tuple[httpx.AsyncClient, list[httpx.Request]]:
    queue = list(responses)
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item

    transport = httpx.MockTransport(handler)
    return httpx.AsyncClient(transport=transport, base_url="http://api.test"), seen


def status(code: int, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(code, json={}, headers=headers)


class AsyncRecorder:
    """Замість asyncio.sleep запамʼятовує, скільки б ми спали."""

    def __init__(self) -> None:
        self.waits: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def run(client: httpx.AsyncClient, policy: RetryPolicy, sleep: AsyncRecorder) -> httpx.Response:
    async def go() -> httpx.Response:
        async with client:
            return await aget_with_retries(client, "/v", policy, sleep=sleep)

    return asyncio.run(go())


def test_policy_is_shared_not_copied() -> None:
    shared = vars(async_client)
    assert shared["RETRYABLE_STATUS"] is http_client.RETRYABLE_STATUS
    assert shared["RetryPolicy"] is http_client.RetryPolicy
    assert shared["retry_after"] is http_client.retry_after


def test_success_once() -> None:
    client, seen = client_returning(status(200))

    assert run(client, NO_JITTER, AsyncRecorder()).status_code == 200
    assert len(seen) == 1


@pytest.mark.parametrize("code", sorted(RETRYABLE_STATUS))
def test_retryable_status(code: int) -> None:
    client, seen = client_returning(status(code), status(200))

    run(client, NO_JITTER, AsyncRecorder())

    assert len(seen) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404, 422])
def test_client_errors_are_final(code: int) -> None:
    client, seen = client_returning(status(code))

    with pytest.raises(SourceError, match=f"HTTP {code}"):
        run(client, NO_JITTER, AsyncRecorder())
    assert len(seen) == 1


def test_backoff_and_retry_after() -> None:
    client, _ = client_returning(status(500), status(429, {"Retry-After": "2"}), status(200))
    sleep = AsyncRecorder()

    run(client, NO_JITTER, sleep)

    assert sleep.waits == [0.5, 2.0]


def test_transport_error_cause_is_kept() -> None:
    client, seen = client_returning(httpx.ReadTimeout("slow"))

    with pytest.raises(SourceError, match="вичерпано 4 спроб") as exc:
        run(client, NO_JITTER, AsyncRecorder())

    assert isinstance(exc.value.__cause__, httpx.ReadTimeout)
    assert len(seen) == 4


def test_transport_error_then_success() -> None:
    client, seen = client_returning(httpx.ConnectError("refused"), status(200))
    sleep = AsyncRecorder()

    assert run(client, NO_JITTER, sleep).status_code == 200
    assert sleep.waits == [0.5]


def test_exhausted_status_raises() -> None:
    client, seen = client_returning(status(503))

    with pytest.raises(SourceError, match="вичерпано"):
        run(client, NO_JITTER, AsyncRecorder())
    assert len(seen) == 4


def test_retry_after_is_capped() -> None:
    client, _ = client_returning(status(429, {"Retry-After": "300"}), status(200))
    sleep = AsyncRecorder()

    run(client, RetryPolicy(jitter=0.0, retry_after_max=60.0), sleep)

    assert sleep.waits == [60.0]


def test_waiting_does_not_block_the_event_loop() -> None:
    """Пауза між спробами має звільняти цикл подій для інших задач."""
    client, _ = client_returning(status(503), status(200))
    order: list[str] = []

    async def neighbour() -> None:
        await asyncio.sleep(0.01)
        order.append("сусідня задача")

    async def request() -> None:
        async with client:
            await aget_with_retries(client, "/v", RetryPolicy(backoff_base=0.05, jitter=0.0))
        order.append("запит")

    async def go() -> list[str]:
        await asyncio.gather(request(), neighbour())
        return order

    assert asyncio.run(go()) == ["сусідня задача", "запит"]


def test_client_pool_matches_concurrency() -> None:
    client = make_async_client("http://api.test", token="t-4417", concurrency=7)
    pool = client._transport._pool  # type: ignore[attr-defined]

    assert pool._max_connections == 7 and pool._max_keepalive_connections == 7
    assert client.headers["Authorization"] == "Bearer t-4417"
    assert "Authorization" not in make_async_client("http://api.test").headers
    asyncio.run(client.aclose())
