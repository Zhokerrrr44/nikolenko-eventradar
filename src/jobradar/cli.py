import argparse
import time
import tracemalloc
from itertools import islice
from pathlib import Path

from .services.pipeline import PipelineStats, batched, build_pipeline, collect


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobradar")
    parser.add_argument("path", type=Path, help="файл із даними (.json або .jsonl)")
    parser.add_argument("--stats", action="store_true", help="показати час і пік пам'яті")
    parser.add_argument("--preview", type=int, metavar="N", help="показати перші N записів")
    parser.add_argument("--batch-size", type=int, metavar="N", help="порахувати пакети по N")
    return parser


def print_stats(stats: PipelineStats) -> None:
    print(f"Прочитано записів:   {stats.read}")
    print(f"Відхилено:           {stats.invalid}")
    print(f"Дублікатів:          {stats.duplicates}")
    print(f"Залишилось:          {stats.kept}")
    if stats.salary_avg is not None:
        print(
            f"Зарплата: min={stats.salary_min} max={stats.salary_max} "
            f"avg={stats.salary_avg:.0f}"
        )
    for city, count in stats.by_city.most_common():
        print(f"  {city}: {count}")


def main() -> None:
    args = build_parser().parse_args()
    stats = PipelineStats()
    pipeline = build_pipeline(args.path, stats)

    if args.preview:
        for vacancy in islice(pipeline, args.preview):
            print(vacancy)
        print(f"прочитано рядків: {stats.read}")
        return

    if args.batch_size:
        count = sum(1 for _ in batched(pipeline, args.batch_size))
        print(f"Пакетів по {args.batch_size}: {count}")
        return

    if args.stats:
        tracemalloc.start()
        t0 = time.perf_counter()
    collect(pipeline, stats)
    print_stats(stats)
    if args.stats:
        elapsed = time.perf_counter() - t0
        peak = tracemalloc.get_traced_memory()[1] / 1024 / 1024
        tracemalloc.stop()
        print(f"Час: {elapsed:.2f} с, пік пам'яті: {peak:.1f} МБ")


if __name__ == "__main__":
    main()
