"""Підключення до бази, фабрика сесій і межа транзакції."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from ..errors import StorageError


def make_engine(path: Path, echo: bool = False) -> Engine:
    # Веб-сервер обробляє запити в різних потоках; безпеку дає окрема сесія на кожен запит.
    engine = create_engine(
        f"sqlite:///{path}", echo=echo, connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(connection: Any, _record: Any) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Одна транзакція: коміт на виході, відкат на будь-якій помилці."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception as exc:
        session.rollback()
        raise StorageError("transaction failed") from exc
    finally:
        session.close()
