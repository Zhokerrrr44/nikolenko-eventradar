"""Джерело HTTP-API: читає вакансії сторінками, доки сервер їх віддає."""

import logging
from collections.abc import Iterator
from typing import Any

import httpx

from ..errors import SourceError
from .http_client import DEFAULT_TIMEOUT, RetryPolicy, get_with_retries

logger = logging.getLogger(__name__)

MAX_PAGES = 1000


def make_client(base_url: str, token: str = "") -> httpx.Client:
    """Один клієнт на весь прогін: зʼєднання перевикористовуються."""
    headers = {"Accept": "application/json", "User-Agent": "jobradar/0.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(base_url=base_url, headers=headers, timeout=DEFAULT_TIMEOUT)


class ApiSource:
    """Читає вакансії сторінками, доки сервер їх віддає."""

    name = "api"

    def __init__(
        self,
        client: httpx.Client,
        policy: RetryPolicy | None = None,
        path: str = "/vacancies",
        page_size: int = 100,
    ) -> None:
        self._client = client
        self._policy = policy or RetryPolicy()
        self._path = path
        self._page_size = page_size

    def read(self) -> Iterator[dict[str, Any]]:
        for page in range(1, MAX_PAGES + 1):
            items = self._fetch_page(page)
            if not items:
                logger.info("сторінка %d порожня – читання завершено", page)
                return
            logger.debug("сторінка %d: %d записів", page, len(items))
            yield from items
        raise SourceError(f"перевищено межу в {MAX_PAGES} сторінок")

    def _fetch_page(self, page: int) -> list[dict[str, Any]]:
        params = {"page": page, "per_page": self._page_size}
        response = get_with_retries(self._client, self._path, self._policy, params=params)
        try:
            payload = response.json()
        except ValueError as exc:  # JSONDecodeError — нащадок ValueError
            raise SourceError(f"{self._path}: відповідь не є JSON") from exc
        if isinstance(payload, list):
            items: list[dict[str, Any]] = payload
            return items
        if isinstance(payload, dict) and isinstance(payload.get("items"), list):
            nested: list[dict[str, Any]] = payload["items"]
            return nested
        raise SourceError(f"{self._path}: неочікувана структура відповіді")
