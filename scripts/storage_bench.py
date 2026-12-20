"""Вимірювання для STORAGE.md: вплив індексу й межі транзакції.

Запуск: python scripts/storage_bench.py data/jobradar.db
Працює з копією бази, оригінал не змінюється.
"""

import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path


def timed(
    conn: sqlite3.Connection, sql: str, params: tuple[object, ...] = (), n: int = 30
) -> float:
    """Медіана часу виконання запиту в мілісекундах."""
    samples = []
    for _ in range(n):
        t0 = time.perf_counter()
        conn.execute(sql, params).fetchall()
        samples.append((time.perf_counter() - t0) * 1000)
    return statistics.median(samples)


def plan(conn: sqlite3.Connection, sql: str, params: tuple[object, ...] = ()) -> str:
    return "; ".join(row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params))


def index_experiment(db: Path) -> None:
    conn = sqlite3.connect(db)
    total, companies, cities = conn.execute(
        "SELECT COUNT(*), COUNT(DISTINCT company), COUNT(DISTINCT city) FROM vacancies"
    ).fetchone()
    print(f"рядків: {total}, різних компаній: {companies}, різних міст: {cities}")
    queries = [
        (
            "WHERE company = ?",
            "SELECT * FROM vacancies WHERE company = ?",
            ("Company 17",),
            "ix_vacancies_company",
            "company",
        ),
        (
            "WHERE city = ? LIMIT 20",
            "SELECT * FROM vacancies WHERE city = ? LIMIT 20",
            ("Львів",),
            "ix_vacancies_city",
            "city",
        ),
        (
            "GROUP BY city",
            "SELECT city, COUNT(*) FROM vacancies GROUP BY city",
            (),
            "ix_vacancies_city",
            "city",
        ),
    ]
    for label, sql, params, index, column in queries:
        conn.execute(f"DROP INDEX IF EXISTS {index}")
        conn.commit()
        conn.execute("VACUUM")
        size_before = db.stat().st_size
        before, plan_before = timed(conn, sql, params), plan(conn, sql, params)
        conn.execute(f"CREATE INDEX {index} ON vacancies ({column})")
        conn.commit()
        conn.execute("VACUUM")
        size_after = db.stat().st_size
        after, plan_after = timed(conn, sql, params), plan(conn, sql, params)
        print(
            f"{label:24} без індексу {before:8.2f} мс | з індексом {after:7.2f} мс | "
            f"×{before / after:6.1f}"
        )
        print(f"{'':24} план до:    {plan_before}")
        print(f"{'':24} план після: {plan_after}")
        print(f"{'':24} розмір файлу: {size_before / 1e6:.1f} МБ -> {size_after / 1e6:.1f} МБ")
    conn.close()


def transaction_experiment(n: int = 20_000) -> None:
    rows = [(f"dev {i}", f"Company {i % 4000}", 500 + i % 4500, "Київ") for i in range(n)]
    ddl = (
        "CREATE TABLE v (id INTEGER PRIMARY KEY, title TEXT, company TEXT, salary INTEGER, "
        "city TEXT, UNIQUE (title, company))"
    )
    sql = "INSERT INTO v (title, company, salary, city) VALUES (?, ?, ?, ?)"
    with tempfile.TemporaryDirectory() as tmp:
        for label in (
            "коміт після кожного рядка",
            "одна транзакція",
            "executemany, одна транзакція",
        ):
            path = Path(tmp) / f"{abs(hash(label))}.db"
            conn = sqlite3.connect(path)
            conn.execute(ddl)
            conn.commit()
            t0 = time.perf_counter()
            if label.startswith("коміт"):
                for row in rows:
                    conn.execute(sql, row)
                    conn.commit()
            elif label.startswith("одна"):
                for row in rows:
                    conn.execute(sql, row)
                conn.commit()
            else:
                conn.executemany(sql, rows)
                conn.commit()
            elapsed = time.perf_counter() - t0
            conn.close()
            print(f"{label:30} {elapsed:7.2f} с  {n / elapsed:10,.0f} рядків/с")


if __name__ == "__main__":
    source = Path(sys.argv[1] if len(sys.argv) > 1 else "data/jobradar.db")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "bench.db"
        shutil.copy(source, copy)
        print("== Дослід 1: індекси ==")
        index_experiment(copy)
    print("== Дослід 2: межа транзакції (20 000 рядків) ==")
    transaction_experiment()
