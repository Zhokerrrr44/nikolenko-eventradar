# STORAGE — сховище, міграції та вимірювання

## Схема

```sql
CREATE TABLE vacancies (
    id INTEGER NOT NULL,
    title VARCHAR(200) NOT NULL,
    company VARCHAR(200) NOT NULL,
    salary INTEGER,                 -- NULL = «за домовленістю», не 0
    city VARCHAR(100) NOT NULL,
    created_at DATETIME NOT NULL,   -- UTC без часового поясу
    PRIMARY KEY (id),
    CONSTRAINT uq_vacancies_title_company UNIQUE (title, company)
);
CREATE INDEX ix_vacancies_city ON vacancies (city);
```

Шари: `storage/models.py` (`VacancyRow`), `storage/db.py` (engine, фабрика сесій,
`session_scope`), `storage/repository.py` (`SqlVacancyRepository`). Сервіси бачать лише
протокол `VacancyRepository` з `services/ports.py`; контракти import-linter: *Services do not
know adapters* (включно зі storage), *Storage knows only the domain*.

## Міграції (Alembic)

| Ревізія        | Опис            | upgrade                         | downgrade        |
|----------------|-----------------|---------------------------------|------------------|
| `cb426be57d5c` | initial schema  | створює таблицю `vacancies` з унікальним обмеженням | `drop_table` |
| `0284825a350b` | index on city   | `create_index ix_vacancies_city` (batch-режим SQLite) | `drop_index` |

Перевірено: `alembic upgrade head` → `alembic downgrade -1` (current = `cb426be57d5c`) →
`alembic upgrade head` → `alembic check`: *No new upgrade operations detected.*
У `migrations/env.py` — `target_metadata = Base.metadata` і `render_as_batch=True`.

## Ідемпотентність

```
$ jobradar data/large.jsonl --db data/jobradar.db     # перший запуск
Залишилось:          179800
Записано в базу:     179800
$ jobradar data/large.jsonl --db data/jobradar.db     # другий запуск
Залишилось:          179800
Записано в базу:     0
```

Гарантію дає база: `UNIQUE (title, company)` + `INSERT ... ON CONFLICT DO NOTHING`, а не
перевірка «спочатку пошукай, потім встав».

## Дослід 1: індекси (`python scripts/storage_bench.py data/jobradar.db`)

Таблиця на 179 800 рядків; 3 596 різних компаній, 5 різних міст. Медіана 30 запусків.

| Запит                         | Без індексу | З індексом | Прискорення | План після                                  |
|-------------------------------|-------------|------------|-------------|---------------------------------------------|
| `WHERE company = ?`           | 6,92 мс     | 0,04 мс    | ×184        | `SEARCH ... USING INDEX ix_vacancies_company` |
| `WHERE city = ? LIMIT 20`     | 0,02 мс     | 0,02 мс    | ×1,0        | `SEARCH ... USING INDEX ix_vacancies_city`  |
| `GROUP BY city`               | 38,23 мс    | 12,90 мс   | ×3,0        | `SCAN ... USING COVERING INDEX`             |

План без індексу — `SCAN vacancies` (для GROUP BY ще й `USE TEMP B-TREE`).
Висока вибірковість (компанія) дає прискорення на два порядки. Низька (місто, 5 значень) разом
із `LIMIT 20` — нічого: базі й так досить прочитати кілька перших рядків. Для `GROUP BY city`
індекс покривний — таблицю не читають узагалі.

**Ціна індексу:** індекс за компанією збільшив файл з 26,1 до 29,8 МБ (+14 %), і кожна вставка
тепер оновлює ще й його. Тому в схемі лишився тільки індекс за містом — під запити
`by_city` / `top_cities`, які застосунок справді виконує.

## Дослід 2: межа транзакції (20 000 рядків)

| Як пишемо                      | Час     | Рядків за секунду |
|--------------------------------|---------|-------------------|
| коміт після кожного рядка      | 9,22 с  | 2 170             |
| одна транзакція                | 0,03 с  | 790 450           |
| executemany, одна транзакція   | 0,02 с  | 1 094 794         |

Коміт після кожного рядка повільніший приблизно у **360 разів**: кожен коміт чекає фізичного
запису на диск. Тому репозиторій пише пачками по 500 рядків одним запитом, а межу транзакції
задає `session_scope` — один запуск застосунку = одна транзакція.
