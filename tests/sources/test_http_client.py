"""Політика повторів: жоден тест не ходить у мережу і не чекає насправді."""

from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from jobradar.errors import SourceError
from jobradar.sources.http_client import (
    DEFAULT_TIMEOUT,
    RETRYABLE_STATUS,
    RetryPolicy,
    get_with_retries,
    retry_after,
)

Item = httpx.Response | Exception


def client_returning(*responses: Item) -> tuple[httpx.Client, list[httpx.Request]]:
    """Клієнт, який віддає задані відповіді по черзі (остання повторюється)."""
    queue = list(responses)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api.test"), seen


def status(code: int, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(code, json={"error": code}, headers=headers)


def ok() -> httpx.Response:
    return httpx.Response(200, json={"items": []})


class Recorder:
    """Замість справжнього очікування запамʼятовує, скільки б ми спали."""

    def __init__(self) -> None:
        self.waits: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


NO_JITTER = RetryPolicy(attempts=4, backoff_base=0.5, backoff_max=8.0, jitter=0.0)


def test_success_is_requested_once() -> None:
    client, seen = client_returning(ok())
    sleep = Recorder()

    response = get_with_retries(client, "/vacancies", NO_JITTER, sleep=sleep)

    assert response.status_code == 200
    assert len(seen) == 1 and sleep.waits == []


@pytest.mark.parametrize("code", sorted(RETRYABLE_STATUS))
def test_retryable_status_is_retried(code: int) -> None:
    client, seen = client_returning(status(code), ok())

    get_with_retries(client, "/vacancies", NO_JITTER, sleep=Recorder())

    assert len(seen) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404, 422])
def test_client_error_is_not_retried(code: int) -> None:
    client, seen = client_returning(status(code), ok())

    with pytest.raises(SourceError, match=f"HTTP {code}"):
        get_with_retries(client, "/vacancies", NO_JITTER, sleep=Recorder())

    assert len(seen) == 1


@pytest.mark.parametrize(
    "error",
    [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("cut")],
)
def test_transport_errors_are_retried(error: Exception) -> None:
    client, seen = client_returning(error, ok())

    assert get_with_retries(client, "/v", NO_JITTER, sleep=Recorder()).status_code == 200
    assert len(seen) == 2


def test_exhausted_transport_errors_keep_cause() -> None:
    client, seen = client_returning(httpx.ConnectError("refused"))

    with pytest.raises(SourceError, match="вичерпано 4 спроб") as exc:
        get_with_retries(client, "/v", NO_JITTER, sleep=Recorder())

    assert isinstance(exc.value.__cause__, httpx.ConnectError)
    assert len(seen) == 4


def test_exhausted_status_retries_raise() -> None:
    client, seen = client_returning(status(503))
    sleep = Recorder()

    with pytest.raises(SourceError, match="вичерпано"):
        get_with_retries(client, "/v", NO_JITTER, sleep=sleep)

    assert len(seen) == 4 and len(sleep.waits) == 3


def test_backoff_grows_exponentially() -> None:
    client, _ = client_returning(status(500), status(500), ok())
    sleep = Recorder()

    get_with_retries(client, "/vacancies", NO_JITTER, sleep=sleep)

    assert sleep.waits == [0.5, 1.0]


def test_backoff_is_capped() -> None:
    policy = RetryPolicy(backoff_base=1.0, backoff_max=8.0, jitter=0.0)

    assert [policy.delay(n) for n in range(1, 7)] == [1.0, 2.0, 4.0, 8.0, 8.0, 8.0]


def test_jitter_stays_within_bounds() -> None:
    policy = RetryPolicy(backoff_base=1.0, jitter=0.1)

    delays = [policy.delay(1) for _ in range(200)]

    assert all(1.0 <= d <= 1.1 for d in delays)
    assert len(set(delays)) > 1  # зсув справді випадковий


def test_retry_after_seconds_beats_backoff() -> None:
    client, _ = client_returning(status(429, {"Retry-After": "3"}), ok())
    sleep = Recorder()

    get_with_retries(client, "/v", NO_JITTER, sleep=sleep)

    assert sleep.waits == [3.0]


def test_retry_after_date_is_understood() -> None:
    moment = datetime.now(UTC) + timedelta(seconds=30)
    response = status(503, {"Retry-After": format_datetime(moment, usegmt=True)})

    wait = retry_after(response)

    assert wait is not None and 25 <= wait <= 30


@pytest.mark.parametrize(
    ("header", "expected"), [(None, None), ("abc", None), ("-5", 0.0), ("2.5", 2.5)]
)
def test_retry_after_edge_cases(header: str | None, expected: float | None) -> None:
    headers = {"Retry-After": header} if header is not None else None

    assert retry_after(status(429, headers)) == expected


def test_naive_retry_after_date_is_treated_as_utc() -> None:
    assert retry_after(status(503, {"Retry-After": "Sun, 06 Nov 1994 08:49:37 -0000"})) == 0.0


def test_huge_retry_after_is_capped() -> None:
    client, _ = client_returning(status(429, {"Retry-After": "300"}), ok())
    sleep = Recorder()

    get_with_retries(client, "/v", RetryPolicy(jitter=0.0, retry_after_max=60.0), sleep=sleep)

    assert sleep.waits == [60.0]


def test_default_timeouts_are_split_by_stage() -> None:
    assert (DEFAULT_TIMEOUT.connect, DEFAULT_TIMEOUT.read) == (3.0, 10.0)
    assert DEFAULT_TIMEOUT.pool == 3.0


def test_params_are_sent_as_query() -> None:
    client, seen = client_returning(ok())

    get_with_retries(client, "/v", NO_JITTER, params={"page": 2}, sleep=Recorder())

    assert seen[0].url.params["page"] == "2"
