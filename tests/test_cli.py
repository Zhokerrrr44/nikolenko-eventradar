"""Наскрізні тести: застосунок запускається цілком, як його бачить користувач."""

import logging
from pathlib import Path
from typing import Any

import pytest

from jobradar import logging_setup
from jobradar.cli import main


def test_main_prints_summary(
    jsonl_file: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["jobradar", str(jsonl_file)])

    main()

    out = capsys.readouterr().out
    assert "Прочитано записів:   4" in out
    assert "Залишилось:          2" in out


def test_missing_file_exits_with_code_1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["jobradar", str(tmp_path / "no.jsonl")])

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 1


def test_unsupported_type_is_logged_as_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "data.xml")])

    assert exc.value.code == 1
    assert "unsupported file type: .xml" in caplog.text


def test_preview_reads_only_needed_rows(
    jsonl_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main([str(jsonl_file), "--preview", "1"])

    out = capsys.readouterr().out
    assert "Vacancy(title='python developer'" in out
    assert "прочитано рядків: 1" in out


def test_batch_size_counts_batches(jsonl_file: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main([str(jsonl_file), "--batch-size", "1"])

    assert "Пакетів по 1: 2" in capsys.readouterr().out


def test_two_sources_are_reported(
    jsonl_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    csv_path = tmp_path / "extra.csv"
    csv_path.write_text("title;company;location\nQA;Beta;Одеса\n", encoding="utf-8")

    main([str(jsonl_file), str(csv_path)])

    out = capsys.readouterr().out
    assert "з jsonl: 2" in out and "з csv: 1" in out


def test_setup_configures_root_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(logging, "basicConfig", lambda **kw: calls.append(kw))

    logging_setup.setup("debug")
    assert logging.getLogger("httpx").level == logging.WARNING

    assert calls[0]["level"] == "DEBUG"
    assert "%(levelname)" in calls[0]["format"]


def test_flag_beats_environment(jsonl_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Пріоритет: аргумент командного рядка > змінна середовища > .env."""
    levels: list[str] = []
    monkeypatch.setattr("jobradar.cli.setup", levels.append)
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    monkeypatch.setattr("sys.argv", ["jobradar", str(jsonl_file), "--log-level", "DEBUG"])

    main()

    assert levels == ["DEBUG"]


def test_environment_beats_env_file(
    jsonl_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    levels: list[str] = []
    monkeypatch.setattr("jobradar.cli.setup", levels.append)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("LOG_LEVEL=ERROR\n", encoding="utf-8")
    monkeypatch.setenv("LOG_LEVEL", "WARNING")

    main([str(jsonl_file)])

    assert levels == ["WARNING"]


def test_db_flag_writes_and_is_idempotent(
    jsonl_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = tmp_path / "out.db"

    main([str(jsonl_file), "--db", str(db)])
    first = capsys.readouterr().out
    main([str(jsonl_file), "--db", str(db)])
    second = capsys.readouterr().out

    assert "Записано в базу:     2" in first
    assert "Записано в базу:     0" in second


def test_no_sources_is_an_error(caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(SystemExit) as exc:
        main([])

    assert exc.value.code == 1
    assert "не вказано жодного джерела" in caplog.text


def test_api_url_adds_api_source(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import httpx

    payloads = [
        {"items": [{"title": "Dev", "company": "Acme", "location": "Львів"}]},
        {"items": []},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        return httpx.Response(200, json=payloads[page - 1])

    def fake_client(base_url: str, token: str = "") -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handler), base_url=base_url)

    monkeypatch.setattr("jobradar.cli.make_client", fake_client)

    main(["--api-url", "http://api.test"])

    out = capsys.readouterr().out
    assert "з api: 1" in out and "Львів: 1" in out


def test_async_flag_builds_async_source(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import httpx

    rows = [{"title": f"dev {i}", "company": "Acme", "location": "Київ"} for i in range(150)]

    async def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        return httpx.Response(
            200, json={"items": rows[(page - 1) * 100 : page * 100], "total": 150}
        )

    def fake_async_client(
        base_url: str, token: str = "", concurrency: int = 10
    ) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=base_url)

    monkeypatch.setattr("jobradar.cli.make_async_client", fake_async_client)

    main(["--api-url", "http://api.test", "--async-api", "--concurrency", "3"])

    assert "Залишилось:          150" in capsys.readouterr().out
