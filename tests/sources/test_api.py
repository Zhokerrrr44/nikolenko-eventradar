"""ApiSource: посторінкове, ліниве читання без мережі (httpx.MockTransport)."""

import json
from typing import Any

import httpx
import pytest

from jobradar.errors import SourceError
from jobradar.sources import api
from jobradar.sources.api import ApiSource, make_client
from jobradar.sources.http_client import RetryPolicy

FAST = RetryPolicy(attempts=2, backoff_base=0.0, jitter=0.0)


def vacancies(n: int, start: int = 0) -> list[dict[str, Any]]:
    return [
        {"title": f"dev {i}", "company": "Acme", "location": "Київ"}
        for i in range(start, start + n)
    ]


def pages_client(payloads: list[Any]) -> tuple[httpx.Client, list[httpx.Request]]:
    """Клієнт, що віддає сторінки за номером із параметра page."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        page = int(request.url.params.get("page", "1"))
        body = payloads[min(page, len(payloads)) - 1]
        if isinstance(body, bytes):
            return httpx.Response(200, content=body)
        return httpx.Response(200, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api.test"), seen


def test_reads_all_pages_until_empty() -> None:
    client, seen = pages_client(
        [{"items": vacancies(2, 0)}, {"items": vacancies(2, 2)}, {"items": []}]
    )

    rows = list(ApiSource(client, policy=FAST).read())

    assert [r["title"] for r in rows] == ["dev 0", "dev 1", "dev 2", "dev 3"]
    assert [r.url.params["page"] for r in seen] == ["1", "2", "3"]


def test_reading_is_lazy() -> None:
    """Перша сторінка не має тягнути за собою решту."""
    client, seen = pages_client(
        [{"items": vacancies(2, 0)}, {"items": vacancies(2, 2)}, {"items": []}]
    )

    first = next(iter(ApiSource(client, policy=FAST).read()))

    assert first["title"] == "dev 0"
    assert len(seen) == 1


def test_plain_list_payload_is_accepted() -> None:
    client, _ = pages_client([vacancies(1), []])

    assert len(list(ApiSource(client, policy=FAST).read())) == 1


@pytest.mark.parametrize("payload", [{"data": []}, {"items": "x"}, 42])
def test_unexpected_structure_raises(payload: Any) -> None:
    client, _ = pages_client([payload])

    with pytest.raises(SourceError, match="неочікувана структура"):
        list(ApiSource(client, policy=FAST).read())


def test_broken_json_is_not_retried_and_keeps_cause() -> None:
    client, seen = pages_client([b"{'items': [ not json"])

    with pytest.raises(SourceError, match="не є JSON") as exc:
        list(ApiSource(client, policy=FAST).read())

    assert isinstance(exc.value.__cause__, json.JSONDecodeError)
    assert len(seen) == 1


def test_page_limit_turns_endless_loop_into_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "MAX_PAGES", 3)
    client, seen = pages_client([{"items": vacancies(1)}])  # будь-яка сторінка — те саме

    with pytest.raises(SourceError, match="межу в 3 сторінок"):
        list(ApiSource(client, policy=FAST).read())

    assert len(seen) == 3


def test_page_size_is_sent() -> None:
    client, seen = pages_client([{"items": []}])

    list(ApiSource(client, policy=FAST, page_size=25).read())

    assert seen[0].url.params["per_page"] == "25"


def test_token_is_sent_as_bearer_header() -> None:
    client = make_client("http://api.test", token="secret-4417")

    assert client.headers["Authorization"] == "Bearer secret-4417"
    assert client.timeout.read == 10.0


def test_no_token_no_authorization_header() -> None:
    assert "Authorization" not in make_client("http://api.test").headers


def test_source_name() -> None:
    client, _ = pages_client([[]])

    assert ApiSource(client).name == "api"
