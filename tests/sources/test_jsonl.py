import logging
from pathlib import Path

import pytest

from jobradar.sources.jsonl import JsonlSource


def test_reads_all_rows(jsonl_file: Path) -> None:
    rows = list(JsonlSource(jsonl_file).read())

    assert len(rows) == 4
    assert rows[0]["company"] == "Acme"


def test_malformed_line_is_skipped_and_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "broken.jsonl"
    path.write_text('{"a": 1}\n{not json}\n\n{"a": 2}\n', encoding="utf-8")
    caplog.set_level(logging.DEBUG, logger="jobradar.sources.jsonl")

    rows = list(JsonlSource(path).read())

    assert rows == [{"a": 1}, {"a": 2}]
    assert "skip malformed line 2" in caplog.text


def test_source_has_name() -> None:
    assert JsonlSource(Path("x.jsonl")).name == "jsonl"
