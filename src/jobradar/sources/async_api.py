"""Асинхронне джерело HTTP-API: сторінки читаються паралельно під семафором."""

import asyncio
import logging
import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx

from ..errors import SourceError
from .api import MAX_PAGES
from .async_client import aget_with_retries
from .http_client import RetryPolicy

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PageData:
    items: list[dict[str, Any]]
    total: int | None


class AsyncApiSource:
    """Реалізує той самий протокол Source: атрибут name і синхронний read()."""

    name = "api"

    def __init__(
        self,
        client: httpx.AsyncClient,
        concurrency: int = 10,
        policy: RetryPolicy | None = None,
        path: str = "/vacancies",
        page_size: int = 100,
    ) -> None:
        if concurrency < 1:
            raise ValueError("concurrency must be >= 1")
        self._client = client
        self._concurrency = concurrency
        self._policy = policy or RetryPolicy()
        self._path = path
        self._page_size = page_size

    def read(self) -> Iterator[dict[str, Any]]:
        """Міст у синхронний світ: конвеєр не знає про асинхронність."""
        yield from asyncio.run(self._collect())

    async def _collect(self) -> list[dict[str, Any]]:
        async with self._client:  # клієнт закривається в тому ж циклі подій, де працював
            return await self.fetch_all()

    async def fetch_all(self) -> list[dict[str, Any]]:
        """Збирає всі сторінки; повертає записи в порядку сторінок."""
        first = await self._fetch_page(1)
        if not first.items:
            return []
        if first.total is None:
            if len(first.items) < self._page_size:
                return first.items  # неповна перша сторінка очевидно єдина
            raise SourceError(
                f"{self._path}: сервер не повідомляє total — паралельне читання неможливе"
            )
        pages = self._page_count(first.total)
        if pages <= 1:
            return first.items

        semaphore = asyncio.Semaphore(self._concurrency)

        async def one(number: int) -> list[dict[str, Any]]:
            async with semaphore:  # не більше N запитів одночасно
                return (await self._fetch_page(number)).items

        logger.info("сторінок: %d, одночасних запитів: %d", pages, self._concurrency)
        rest = await asyncio.gather(*(one(n) for n in range(2, pages + 1)))

        items = list(first.items)
        for page_items in rest:  # порядок gather збігається з порядком задач
            items.extend(page_items)
        return items

    def _page_count(self, total: int) -> int:
        pages = math.ceil(total / self._page_size)
        if pages > MAX_PAGES:
            raise SourceError(f"перевищено межу в {MAX_PAGES} сторінок ({pages})")
        return pages

    async def _fetch_page(self, page: int) -> PageData:
        params = {"page": page, "per_page": self._page_size}
        response = await aget_with_retries(self._client, self._path, self._policy, params=params)
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceError(f"{self._path}: відповідь не є JSON") from exc
        if isinstance(payload, dict) and isinstance(payload.get("items"), list):
            items: list[dict[str, Any]] = payload["items"]
            total = payload.get("total")
            return PageData(items, total if isinstance(total, int) else None)
        if isinstance(payload, list):
            plain: list[dict[str, Any]] = payload
            return PageData(plain, None)
        raise SourceError(f"{self._path}: неочікувана структура відповіді")
