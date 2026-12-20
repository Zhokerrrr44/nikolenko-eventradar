"""Точка входу й композиційний корінь: єдине місце, що знає конкретні джерела."""

import argparse
from collections.abc import Callable
from itertools import islice
from pathlib import Path

from .services.pipeline import Pipeline, PipelineStats, batched
from .services.ports import Source
from .sources.csv_file import CsvSource
from .sources.json_array import JsonArraySource
from .sources.jsonl import JsonlSource

FACTORIES: dict[str, Callable[[Path], Source]] = {
    ".jsonl": JsonlSource,
    ".json": JsonArraySource,
    ".csv": CsvSource,  # єдина зміна поза sources/
}


def build_source(path: Path) -> Source:
    try:
        factory = FACTORIES[path.suffix]
    except KeyError:
        raise SystemExit(f"unsupported file type: {path.suffix}") from None
    return factory(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobradar")
    parser.add_argument("paths", nargs="+", type=Path, help="файли з даними")
    parser.add_argument("--preview", type=int, metavar="N", help="показати перші N записів")
    parser.add_argument("--batch-size", type=int, metavar="N", help="порахувати пакети по N")
    return parser


def print_stats(stats: PipelineStats) -> None:
    print(f"Прочитано записів:   {stats.read}")
    print(f"Відхилено:           {stats.invalid}")
    print(f"Дублікатів:          {stats.duplicates}")
    print(f"Залишилось:          {stats.kept}")
    for name, count in stats.by_source.items():
        print(f"  з {name}: {count}")


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    sources = [build_source(p) for p in args.paths]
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

    stats = pipeline.run()
    print_stats(stats)


if __name__ == "__main__":
    main()
