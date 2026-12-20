"""Залежності веб-частини — її композиційний корінь (як cli.py для командного рядка).

Час життя: налаштування й двигун — весь процес; сесія й репозиторій — один запит.
"""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from ..config import Settings
from ..services.ports import VacancyRepository
from ..storage.db import make_engine, make_session_factory
from ..storage.models import Base
from ..storage.repository import SqlVacancyRepository


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Налаштування читаються з середовища один раз на процес."""
    return Settings()


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Двигун бази — один на процес: він тримає пул зʼєднань."""
    engine = make_engine(get_settings().db_path)
    Base.metadata.create_all(engine)
    return engine


def get_session() -> Iterator[Session]:
    """Сесія живе рівно один запит: коміт після успіху, відкат на помилці."""
    session = make_session_factory(get_engine())()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_repository(session: Annotated[Session, Depends(get_session)]) -> VacancyRepository:
    return SqlVacancyRepository(session)


# залежність описується один раз і далі використовується як тип
Repo = Annotated[VacancyRepository, Depends(get_repository)]
