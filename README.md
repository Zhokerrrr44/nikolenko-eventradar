# JobRadar

Навчальний проєкт курсу «Python-програмування»: агрегатор вакансій — збір, нормалізація й аналітика попиту.
Виконав: студент групи КН-4.01 Ніколенко Є.О., варіант 10.

## Про проєкт

JobRadar збирає вакансії із зовнішніх джерел (файли вивантажень і відкриті HTTP-API
job-платформ), приводить їх до єдиного вигляду, прибирає дублікати й рахує, на які
технології і в яких містах найбільший попит. Продукт розв'язує задачу, з якою стикається
кожен, хто шукає роботу або планує навчання: оголошення розкидані по різних сайтах, повторюються
й мають різний формат, тож загальної картини ринку не видно. Користувачі — студенти та
початківці в ІТ, які обирають напрям розвитку, а також викладачі й кар'єрні центри, яким
потрібна статистика попиту за регіонами. Для роботи потрібні дані про вакансії: назва посади,
компанія, зарплата (якщо вказана) і місто; обсяг — від кількох сотень записів, щоб аналіз мав
сенс. Джерела безкоштовні й доступні без ручного введення. Тема обрана як базова тема курсу
(JobRadar), яка відповідає вимогам до індивідуального проєкту: зовнішнє джерело даних,
збереження в базі, програмний інтерфейс і можливість розгортання.

## Нормалізація назв

Назви вакансій із різних джерел відрізняються регістром і пробілами, тому перед
дедуплікацією вони нормалізуються функцією `jobradar.domain.text.normalize_title`:
усі пробільні символи стискаються до одного пробілу, крайні пробіли прибираються, текст
переводиться в нижній регістр. Приклад: `"  Python   DEVELOPER "` → `"python developer"`.

## Швидкий старт

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pre-commit install
python scripts/make_dataset.py     # data/large.jsonl, 200 000 записів
```

## Команди

| Що зробити | Команда |
|------------|---------|
| статистика з файлу (.json / .jsonl / .csv) | `jobradar data/vacancies.json` |
| кілька джерел одним прогоном | `jobradar data/large.jsonl data/extra.csv` |
| перші N записів (ліниво) | `jobradar data/large.jsonl --preview 5` |
| зберегти в SQLite (ідемпотентно) | `jobradar data/large.jsonl --db data/jobradar.db` |
| міграції схеми | `alembic upgrade head`, `alembic downgrade -1`, `alembic check` |
| підставний API | `python scripts/fake_api.py --port 8099 [--total 2000 --latency 0.1]` |
| збір з HTTP-API | `jobradar --api-url http://127.0.0.1:8099 --db data/api.db` |
| паралельний збір | `jobradar --api-url http://127.0.0.1:8099 --async-api --concurrency 10` |
| REST API | `uvicorn jobradar.api.app:app --reload` → http://127.0.0.1:8000/docs |
| рівень журналу | `--log-level DEBUG` або `LOG_LEVEL` у `.env` (див. `.env.example`) |
| перевірки | `ruff check . && mypy src tests scripts && lint-imports && pytest` |

## Архітектура

```
src/jobradar/
├── domain/      Vacancy (frozen, інваріанти), нормалізація назв — без залежностей
├── services/    Pipeline, VacancyIn (валідація межі), порти Source / VacancySink / VacancyRepository
├── sources/     JsonlSource, JsonArraySource, CsvSource, ApiSource, AsyncApiSource, HTTP-клієнти
├── storage/     SQLAlchemy-моделі, session_scope, SqlVacancyRepository
├── api/         FastAPI: схеми, залежності, маршрути
├── cli.py       композиційний корінь командного рядка
└── config.py    Settings (pydantic-settings) і mask()
```

Правила залежностей перевіряє import-linter (`[tool.importlinter]` у `pyproject.toml`).

## Звіти практичних занять

| Заняття | Гілка | Документ |
|---------|-------|----------|
| ПЗ1 Середовище й репозиторій | `feature/project-skeleton` | цей README |
| ПЗ2 Git-процес і рецензування | `feature/title-normalizer` | `CONTRIBUTING.md` |
| ПЗ3 Ідіоматичний Python | `refactor/domain-core` | `REFACTORING.md` |
| ПЗ4 Генераторний конвеєр | `feature/streaming-pipeline` | `PIPELINE.md` |
| ПЗ5 Типізація | `feature/typed-domain` | `TYPING.md` |
| ПЗ6 Шари й протоколи | `refactor/layers` | — |
| ПЗ7 Помилки, журнал, конфігурація | `feature/errors-logging` | — |
| ПЗ8 Тести | `feature/domain-tests` | `TESTING.md` |
| ПЗ9 База даних і міграції | `feature/storage` | `STORAGE.md` |
| ПЗ10 HTTP-клієнт | `feature/http-source` | `API.md` |
| ПЗ11 REST API | `feature/rest-api` | `REST.md` |
| ПЗ12 Асинхронний збирач | `feature/async-collector` | `ASYNC.md` |

Гілки йдуть ланцюжком: кожна відгалужена від попередньої, тому pull request-и зливаються в
`main` по черзі, від ПЗ1 до ПЗ12.
