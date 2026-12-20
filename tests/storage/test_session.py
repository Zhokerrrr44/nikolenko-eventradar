from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from jobradar.domain.models import Vacancy
from jobradar.errors import StorageError
from jobradar.storage.db import make_engine, session_scope
from jobradar.storage.models import utcnow
from jobradar.storage.repository import SqlVacancyRepository

ROWS = [Vacancy("dev", "Acme", 1500, "Київ"), Vacancy("qa", "Beta", None, "Львів")]


def test_commit_on_success(factory: sessionmaker[Session]) -> None:
    with session_scope(factory) as session:
        SqlVacancyRepository(session).add_many(ROWS)

    with session_scope(factory) as session:
        assert SqlVacancyRepository(session).count() == 2


def test_failed_transaction_rolls_everything_back(factory: sessionmaker[Session]) -> None:
    """Помилка в середині транзакції не має лишити половину записів."""

    with (
        pytest.raises(StorageError, match="transaction failed") as exc,
        session_scope(factory) as session,
    ):
        SqlVacancyRepository(session).add_many(ROWS)
        raise RuntimeError("щось пішло не так уже після запису")

    assert isinstance(exc.value.__cause__, RuntimeError)
    with session_scope(factory) as session:
        assert SqlVacancyRepository(session).count() == 0


def test_foreign_keys_are_enabled(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "fk.db")
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
    engine.dispose()


def test_utcnow_is_naive() -> None:
    assert utcnow().tzinfo is None
