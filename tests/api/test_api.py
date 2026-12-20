"""Інтеграційні тести REST API на TestClient: без запуску сервера й без мережі."""

from collections.abc import Iterable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from jobradar.api.deps import get_repository
from jobradar.domain.models import Vacancy
from jobradar.errors import StorageError

# ------------------------------------------------------------------ здоров'я


def test_health_on_empty_storage(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "vacancies": 0}


def test_health_counts_records(filled: TestClient) -> None:
    assert filled.get("/health").json()["vacancies"] == 5


# ------------------------------------------------------------------ перелік


def test_empty_list(client: TestClient) -> None:
    assert client.get("/vacancies").json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_with_data(filled: TestClient) -> None:
    body = filled.get("/vacancies").json()

    assert body["total"] == 5
    assert [item["id"] for item in body["items"]] == [1, 2, 3, 4, 5]


def test_item_shape(filled: TestClient) -> None:
    item = filled.get("/vacancies").json()["items"][1]

    assert item == {"id": 2, "title": "data analyst", "company": "Beta", "salary": None,
                    "city": "Львів"}  # fmt: skip


def test_filter_by_city(filled: TestClient) -> None:
    body = filled.get("/vacancies", params={"city": "Львів"}).json()

    assert body["total"] == 2
    assert {item["city"] for item in body["items"]} == {"Львів"}


def test_filter_by_min_salary(filled: TestClient) -> None:
    body = filled.get("/vacancies", params={"min_salary": 3000}).json()

    assert [item["title"] for item in body["items"]] == ["devops engineer", "ml engineer"]


def test_filters_together(filled: TestClient) -> None:
    body = filled.get("/vacancies", params={"city": "Київ", "min_salary": 3000}).json()

    assert body["total"] == 1 and body["items"][0]["title"] == "ml engineer"


def test_unknown_city_gives_empty_page(filled: TestClient) -> None:
    body = filled.get("/vacancies", params={"city": "Ужгород"}).json()

    assert body["items"] == [] and body["total"] == 0


def test_limit_cuts_page_but_not_total(filled: TestClient) -> None:
    body = filled.get("/vacancies", params={"limit": 2}).json()

    assert len(body["items"]) == 2 and body["total"] == 5


def test_offset_moves_window(filled: TestClient) -> None:
    body = filled.get("/vacancies", params={"limit": 2, "offset": 3}).json()

    assert [item["id"] for item in body["items"]] == [4, 5]


def test_pages_do_not_overlap(filled: TestClient) -> None:
    first = filled.get("/vacancies", params={"limit": 3}).json()["items"]
    second = filled.get("/vacancies", params={"limit": 3, "offset": 3}).json()["items"]

    assert {i["id"] for i in first}.isdisjoint({i["id"] for i in second})


@pytest.mark.parametrize(
    ("params", "loc"),
    [
        ({"limit": 0}, ["query", "limit"]),
        ({"limit": 101}, ["query", "limit"]),
        ({"limit": 1000}, ["query", "limit"]),
        ({"offset": -1}, ["query", "offset"]),
        ({"min_salary": -5}, ["query", "min_salary"]),
        ({"limit": "abc"}, ["query", "limit"]),
    ],
)
def test_bad_query_gives_422_with_loc(
    client: TestClient, params: dict[str, object], loc: list[str]
) -> None:
    response = client.get("/vacancies", params=params)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == loc


# ------------------------------------------------------------- одна вакансія


def test_get_one(filled: TestClient) -> None:
    response = filled.get("/vacancies/3")

    assert response.status_code == 200
    assert response.json()["title"] == "devops engineer"


def test_get_missing_is_404(filled: TestClient) -> None:
    response = filled.get("/vacancies/999")

    assert response.status_code == 404
    assert "999" in response.json()["detail"]
    assert "Traceback" not in response.text


def test_get_non_numeric_id_is_422(client: TestClient) -> None:
    response = client.get("/vacancies/abc")

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "vacancy_id"]


# ----------------------------------------------------------------- створення


def test_create_returns_201_and_location_in_list(client: TestClient) -> None:
    response = client.post("/vacancies", json={"title": "Dev", "company": "Nova", "city": "Київ"})

    assert response.status_code == 201
    assert response.json()["id"] == 1
    assert client.get("/vacancies/1").status_code == 200


def test_create_normalizes_title_like_pipeline(client: TestClient) -> None:
    body = client.post(
        "/vacancies", json={"title": " Lead    PYTHON Developer ", "company": "Nova"}
    ).json()

    assert body == {"id": 1, "title": "lead python developer", "company": "Nova",
                    "salary": None, "city": ""}  # fmt: skip


def test_duplicate_gives_409(filled: TestClient) -> None:
    response = filled.post("/vacancies", json={"title": "Python  DEVELOPER", "company": "Acme"})

    assert response.status_code == 409
    assert "уже існує" in response.json()["detail"]


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"title": "", "company": "Nova"}, "title"),
        ({"title": "   ", "company": "Nova"}, "title"),
        ({"title": "Dev"}, "company"),
        ({"title": "Dev", "company": "Nova", "salary": 0}, "salary"),
        ({"title": "Dev", "company": "Nova", "salary": "багато"}, "salary"),
    ],
)
def test_broken_body_gives_422(client: TestClient, payload: dict[str, object], field: str) -> None:
    response = client.post("/vacancies", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


# --------------------------------------------------------------- статистика


def test_city_stats(filled: TestClient) -> None:
    body = filled.get("/stats/cities").json()

    assert body["total"] == 5
    assert body["average_salary"] == pytest.approx((1500 + 3500 + 1200 + 5000) / 4)
    assert body["top_cities"][:2] == [
        {"city": "Київ", "vacancies": 2},
        {"city": "Львів", "vacancies": 2},
    ] or body["top_cities"][:2] == [
        {"city": "Львів", "vacancies": 2},
        {"city": "Київ", "vacancies": 2},
    ]


def test_city_stats_limit_and_bound(filled: TestClient) -> None:
    assert len(filled.get("/stats/cities", params={"limit": 1}).json()["top_cities"]) == 1
    assert filled.get("/stats/cities", params={"limit": 51}).status_code == 422


def test_stats_on_empty_storage(client: TestClient) -> None:
    assert client.get("/stats/cities").json() == {
        "total": 0,
        "average_salary": None,
        "top_cities": [],
    }


# ------------------------------------------------------------------ контракт


def test_openapi_contract(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()

    assert spec["info"]["title"] == "JobRadar API"
    assert set(spec["paths"]) == {"/health", "/vacancies", "/vacancies/{vacancy_id}",
                                  "/stats/cities"}  # fmt: skip
    assert "409" in spec["paths"]["/vacancies"]["post"]["responses"]


def test_docs_page_opens(client: TestClient) -> None:
    response = client.get("/docs")

    assert response.status_code == 200 and "swagger" in response.text.lower()


# ------------------------------------------------------------ збій сховища


class BrokenRepository:
    """Сховище, яке «впало»: будь-який виклик — StorageError."""

    def _fail(self, *args: object, **kwargs: object) -> None:
        raise StorageError("database is locked")

    count = get = search = count_matching = add_one = top_cities = average_salary = _fail

    def add_many(self, vacancies: Iterable[Vacancy]) -> int:
        raise StorageError("database is locked")


@pytest.mark.parametrize("path", ["/health", "/vacancies", "/vacancies/1", "/stats/cities"])
def test_storage_failure_is_503(app: FastAPI, path: str) -> None:
    app.dependency_overrides[get_repository] = BrokenRepository

    response = TestClient(app).get(path)

    assert response.status_code == 503
    assert response.json() == {"detail": "сховище тимчасово недоступне"}
    assert "database is locked" not in response.text
