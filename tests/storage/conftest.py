from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from jobradar.storage.db import make_engine, make_session_factory
from jobradar.storage.models import Base


@pytest.fixture
def factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    """Фабрика сесій над порожньою базою у tmp_path — окремою для кожного тесту."""
    engine = make_engine(tmp_path / "test.db")
    Base.metadata.create_all(engine)
    yield make_session_factory(engine)
    engine.dispose()


@pytest.fixture
def session(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Порожня база на один тест — у тимчасовому каталозі, не в проєкті."""
    db = factory()
    yield db
    db.close()
