from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jobradar.api import deps
from jobradar.api.app import create_app
from jobradar.api.deps import get_session
from jobradar.domain.models import Vacancy
from jobradar.storage.db import make_engine, make_session_factory
from jobradar.storage.models import Base
from jobradar.storage.repository import SqlVacancyRepository


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    engine = make_engine(tmp_path / "api.db")
    Base.metadata.create_all(engine)
    db = make_session_factory(engine)()
    yield db
    db.close()
    engine.dispose()


@pytest.fixture
def app(session: Session) -> Iterator[FastAPI]:
    """Застосунок, у якому справжню сесію підмінено тестовою."""
    application = create_app()
    application.dependency_overrides[get_session] = lambda: session
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


SAMPLE = [
    Vacancy("python developer", "Acme", 1500, "Київ"),
    Vacancy("data analyst", "Beta", None, "Львів"),
    Vacancy("devops engineer", "Gamma", 3500, "Львів"),
    Vacancy("qa engineer", "Delta", 1200, "Одеса"),
    Vacancy("ml engineer", "Omega", 5000, "Київ"),
]


@pytest.fixture
def filled(client: TestClient, session: Session) -> TestClient:
    """Клієнт над базою з п'ятьма вакансіями (id 1–5 у порядку SAMPLE)."""
    SqlVacancyRepository(session).add_many(SAMPLE)
    session.commit()
    return client


@pytest.fixture
def real_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Справжнє складання без підмін: налаштування з середовища, база у tmp_path."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "real.db"))
    deps.get_settings.cache_clear()
    deps.get_engine.cache_clear()
    with TestClient(create_app()) as client:
        yield client
    deps.get_engine().dispose()
    deps.get_settings.cache_clear()
    deps.get_engine.cache_clear()
