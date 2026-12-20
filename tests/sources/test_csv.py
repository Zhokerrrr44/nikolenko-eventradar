from pathlib import Path

import pytest

from jobradar.errors import SourceError
from jobradar.sources.csv_file import CsvSource


def test_reads_rows_with_custom_delimiter(tmp_path: Path) -> None:
    path = tmp_path / "v.csv"
    path.write_text("title;company;salary;location\nDev;Acme;100;Київ\n", encoding="utf-8")

    rows = list(CsvSource(path).read())

    assert rows == [{"title": "Dev", "company": "Acme", "salary": "100", "location": "Київ"}]


def test_missing_file_raises_source_error(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="cannot open"):
        list(CsvSource(tmp_path / "none.csv").read())
