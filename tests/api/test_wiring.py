"""Справжнє складання застосунку без жодних підмін: налаштування, двигун, сесія на запит."""

from fastapi.testclient import TestClient


def test_real_app_starts_on_empty_db(real_client: TestClient) -> None:
    assert real_client.get("/health").json() == {"status": "ok", "vacancies": 0}


def test_data_survives_between_requests(real_client: TestClient) -> None:
    """Різні запити – різні сесії, але та сама база."""
    created = real_client.post(
        "/vacancies", json={"title": "Dev", "company": "Acme", "city": "Київ"}
    ).json()

    assert real_client.get(f"/vacancies/{created['id']}").status_code == 200
    assert real_client.get("/health").json()["vacancies"] == 1


def test_conflict_does_not_break_next_request(real_client: TestClient) -> None:
    real_client.post("/vacancies", json={"title": "Dev", "company": "Acme"})

    assert (
        real_client.post("/vacancies", json={"title": "dev", "company": "Acme"}).status_code == 409
    )
    assert (
        real_client.post("/vacancies", json={"title": "QA", "company": "Acme"}).status_code == 201
    )
    assert real_client.get("/health").json()["vacancies"] == 2


def test_filters_on_real_db(real_client: TestClient) -> None:
    for title, salary in (("a", 1000), ("b", 4000)):
        real_client.post("/vacancies", json={"title": title, "company": "X", "salary": salary})

    body = real_client.get("/vacancies", params={"min_salary": 3000}).json()

    assert body["total"] == 1 and body["items"][0]["title"] == "b"
