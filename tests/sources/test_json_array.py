import json
from pathlib import Path

import pytest

from jobradar.errors import SourceError
from jobradar.sources.json_array import JsonArraySource


def test_reads_array(tmp_path: Path) -> None:
    path = tmp_path / "v.json"
    path.write_text(json.dumps([{"title": "a"}, {"title": "b"}]), encoding="utf-8")

    assert [r["title"] for r in JsonArraySource(path).read()] == ["a", "b"]


@pytest.mark.parametrize(
    ("body", "message"),
    [("{not json", "not a valid JSON document"), ('{"items": []}', "expected a JSON array")],
)
def test_bad_document_raises_source_error(tmp_path: Path, body: str, message: str) -> None:
    path = tmp_path / "v.json"
    path.write_text(body, encoding="utf-8")

    with pytest.raises(SourceError, match=message):
        list(JsonArraySource(path).read())


def test_missing_file_raises_source_error(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="cannot open"):
        list(JsonArraySource(tmp_path / "none.json").read())
