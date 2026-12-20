"""Асинхронний GET із повторами.

Політика повторів не копіюється, а імпортується з http_client: RetryPolicy, RETRYABLE_STATUS
і retry_after спільні для синхронного й асинхронного клієнтів. Відмінність — два слова:
await перед запитом і asyncio.sleep замість time.sleep.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping

import httpx

from ..errors import SourceError
from .http_client import DEFAULT_TIMEOUT, RETRYABLE_STATUS, RetryPolicy, retry_after

logger = logging.getLogger(__name__)

Sleeper = Callable[[float], Awaitable[None]]


def make_async_client(base_url: str, token: str = "", concurrency: int = 10) -> httpx.AsyncClient:
    """Пул з'єднань узгоджено з семафором: рівно стільки, скільки одночасних запитів."""
    headers = {"Accept": "application/json", "User-Agent": "jobradar/0.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    return httpx.AsyncClient(
        base_url=base_url, headers=headers, timeout=DEFAULT_TIMEOUT, limits=limits
    )


async def aget_with_retries(
    client: httpx.AsyncClient,
    url: str,
    policy: RetryPolicy,
    params: Mapping[str, str | int] | None = None,
    sleep: Sleeper = asyncio.sleep,
) -> httpx.Response:
    """GET із повторами; пауза між спробами не блокує цикл подій."""
    last_error: Exception | None = None

    for attempt in range(1, policy.attempts + 1):
        try:
            response = await client.get(url, params=params)
        except httpx.TransportError as exc:
            last_error = exc
            logger.debug("%s: спроба %d — %s", url, attempt, type(exc).__name__)
            if attempt == policy.attempts:
                break
            await sleep(policy.delay(attempt))
            continue

        if response.status_code not in RETRYABLE_STATUS:
            if response.is_error:
                raise SourceError(f"{url} -> HTTP {response.status_code}")
            return response

        logger.debug("%s: спроба %d — HTTP %d", url, attempt, response.status_code)
        if attempt == policy.attempts:
            break
        wait = retry_after(response)
        await sleep(
            min(wait, policy.retry_after_max) if wait is not None else policy.delay(attempt)
        )

    raise SourceError(f"{url}: вичерпано {policy.attempts} спроб") from last_error
