import logging
from pathlib import Path
from typing import Any

import pytest

from jobradar.config import mask
from jobradar.errors import SourceError
from jobradar.services.pipeline import Pipeline
from jobradar.sources.jsonl import JsonlSource
from tests.conftest import FakeSource


def test_invalid_rows_are_logged_as_warning(
    caplog: pytest.LogCaptureFixture, row: dict[str, Any]
) -> None:
    caplog.set_level(logging.DEBUG)

    Pipeline([FakeSource([row, {"title": "", "company": "B"}])]).run()

    assert "skipped 1 invalid rows" in caplog.text
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_progress_is_logged_as_info(caplog: pytest.LogCaptureFixture, row: dict[str, Any]) -> None:
    caplog.set_level(logging.INFO)

    Pipeline([FakeSource([row])]).run()

    assert "start processing 1 source(s)" in caplog.text
    assert "done: kept 1, invalid 0, duplicates 0" in caplog.text


def test_missing_file_raises_source_error(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="cannot open"):
        list(JsonlSource(tmp_path / "no-such.jsonl").read())


def test_source_error_keeps_original_cause(tmp_path: Path) -> None:
    with pytest.raises(SourceError) as exc:
        list(JsonlSource(tmp_path / "no-such.jsonl").read())

    assert isinstance(exc.value.__cause__, FileNotFoundError)


@pytest.mark.parametrize(
    ("secret", "masked"),
    [("super-secret-token-4417", "*******************4417"), ("abcde", "*bcde"), ("abc", "****")],
)
def test_secret_is_masked(secret: str, masked: str) -> None:
    assert mask(secret) == masked
