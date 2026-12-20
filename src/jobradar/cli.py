"""Точка входу й композиційний корінь: єдине місце, що знає конкретні джерела."""

import argparse
import logging
from collections.abc import Callable
from itertools import islice
from pathlib import Path

from .config import Settings, mask
from .errors import JobRadarError, SourceError
from .logging_setup import setup
from .services.pipeline import Pipeline, PipelineStats, batched
from .services.ports import Source
from .sources.api import ApiSource, make_client
from .sources.async_api import AsyncApiSource
from .sources.async_client import make_async_client
from .sources.csv_file import CsvSource
from .sources.json_array import JsonArraySource
from .sources.jsonl import JsonlSource
from .storage.db import make_engine, make_session_factory, session_scope
from .storage.models import Base
from .storage.repository import SqlVacancyRepository

logger = logging.getLogger(__name__)

FACTORIES: dict[str, Callable[[Path], Source]] = {
    ".jsonl": JsonlSource,
    ".json": JsonArraySource,
    ".csv": CsvSource,
}


def build_source(path: Path) -> Source:
    try:
        factory = FACTORIES[path.suffix]
    except KeyError:
        raise SourceError(f"unsupported file type: {path.suffix}") from None
    return factory(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobradar")
    parser.add_argument("paths", nargs="*", type=Path, help="файли з даними")
    parser.add_argument("--api-url", metavar="URL", help="базова адреса HTTP-API вакансій")
    parser.add_argument(
        "--async-api", action="store_true", help="читати сторінки API паралельно (asyncio)"
    )
    parser.add_argument(
        "--concurrency", type=int, default=10, metavar="N", help="скільки запитів одночасно"
    )
    parser.add_argument("--preview", type=int, metavar="N", help="показати перші N записів")
    parser.add_argument("--batch-size", type=int, metavar="N", help="порахувати пакети по N")
    parser.add_argument("--db", type=Path, metavar="PATH", help="зберегти результат у базу SQLite")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="перекриває значення з .env і змінних середовища",
    )
    return parser


def print_stats(stats: PipelineStats, with_storage: bool = False) -> None:
    """Результат роботи — відповідь користувачеві, тому print, а не журнал."""
    print(f"Прочитано записів:   {stats.read}")
    print(f"Відхилено:           {stats.invalid}")
    print(f"Дублікатів:          {stats.duplicates}")
    print(f"Залишилось:          {stats.kept}")
    if with_storage:
        print(f"Записано в базу:     {stats.written}")
    for name, count in stats.by_source.items():
        print(f"  з {name}: {count}")
    for city, count in stats.by_city.most_common(5):
        print(f"  {city}: {count}")


def run_with_storage(sources: list[Source], db_path: Path) -> PipelineStats:
    """Створює схему, якщо її немає, і пише потік вакансій у базу."""
    engine = make_engine(db_path)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    try:
        with session_scope(factory) as session:
            return Pipeline(sources).run_into(SqlVacancyRepository(session))
    finally:
        engine.dispose()


def _build_api_source(args: argparse.Namespace, base_url: str, token: str) -> Source:
    """Один ключ --async-api вирішує, яке джерело збере композиційний корінь."""
    if args.async_api:
        client = make_async_client(base_url, token, concurrency=args.concurrency)
        return AsyncApiSource(client, concurrency=args.concurrency)
    return ApiSource(make_client(base_url, token))


def build_sources(args: argparse.Namespace, settings: Settings) -> list[Source]:
    """Джерела з файлів і (або) з мережі; хоча б одне має бути."""
    sources: list[Source] = [build_source(path) for path in args.paths]
    base_url = args.api_url or settings.api_base_url
    if base_url:
        logger.info("джерело API: %s (токен %s)", base_url, mask(settings.api_token))
        sources.append(_build_api_source(args, base_url, settings.api_token))
    if not sources:
        raise SourceError("не вказано жодного джерела: файл або --api-url")
    return sources


def run(args: argparse.Namespace, settings: Settings) -> None:
    sources = build_sources(args, settings)
    pipeline = Pipeline(sources)

    if args.preview:
        stats = PipelineStats()
        for vacancy in islice(pipeline.stream(stats), args.preview):
            print(vacancy)
        print(f"прочитано рядків: {stats.read}")
        return

    if args.batch_size:
        count = sum(1 for _ in batched(pipeline.stream(PipelineStats()), args.batch_size))
        print(f"Пакетів по {args.batch_size}: {count}")
        return

    if args.db:
        print_stats(run_with_storage(sources, args.db), with_storage=True)
        return
    print_stats(pipeline.run())


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    settings = Settings()
    setup(args.log_level or settings.log_level)

    try:
        run(args, settings)
    except JobRadarError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
