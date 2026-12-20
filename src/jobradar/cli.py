"""Точка входу й композиційний корінь: єдине місце, що знає конкретні джерела."""

import argparse
import logging
from collections.abc import Callable
from itertools import islice
from pathlib import Path

from .config import Settings
from .errors import JobRadarError, SourceError
from .logging_setup import setup
from .services.pipeline import Pipeline, PipelineStats, batched
from .services.ports import Source
from .sources.csv_file import CsvSource
from .sources.json_array import JsonArraySource
from .sources.jsonl import JsonlSource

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
    parser.add_argument("paths", nargs="+", type=Path, help="файли з даними")
    parser.add_argument("--preview", type=int, metavar="N", help="показати перші N записів")
    parser.add_argument("--batch-size", type=int, metavar="N", help="порахувати пакети по N")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="перекриває значення з .env і змінних середовища",
    )
    return parser


def print_stats(stats: PipelineStats) -> None:
    """Результат роботи — відповідь користувачеві, тому print, а не журнал."""
    print(f"Прочитано записів:   {stats.read}")
    print(f"Відхилено:           {stats.invalid}")
    print(f"Дублікатів:          {stats.duplicates}")
    print(f"Залишилось:          {stats.kept}")
    for name, count in stats.by_source.items():
        print(f"  з {name}: {count}")
    for city, count in stats.by_city.most_common(5):
        print(f"  {city}: {count}")


def run(args: argparse.Namespace) -> None:
    sources = [build_source(path) for path in args.paths]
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

    print_stats(pipeline.run())


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    settings = Settings()
    setup(args.log_level or settings.log_level)

    try:
        run(args)
    except JobRadarError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
