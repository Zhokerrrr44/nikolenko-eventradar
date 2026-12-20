# REST — HTTP-API JobRadar на FastAPI

Запуск: `uvicorn jobradar.api.app:app --reload` → http://127.0.0.1:8000/docs (база — `DB_PATH`,
за замовчуванням `data/jobradar.db`).

## Контракт

| Метод і шлях              | Параметри / тіло                                         | Успіх | Помилки |
|---------------------------|----------------------------------------------------------|-------|---------|
| `GET /health`             | —                                                        | 200 `{"status","vacancies"}` | 503 |
| `GET /vacancies`          | `city`, `min_salary ≥ 0`, `limit 1..100` (20), `offset ≥ 0` | 200 `Page` | 422, 503 |
| `GET /vacancies/{id}`     | `id: int`                                                | 200 `VacancyOut` | 404, 422, 503 |
| `POST /vacancies`         | `VacancyCreate {title, company, salary?, city?}`         | 201 `VacancyOut` | 409, 422, 503 |
| `GET /stats/cities`       | `limit 1..50` (5)                                        | 200 `Stats` | 422, 503 |

Коли який код:

- **404** — коректний, але відсутній ідентифікатор (`/vacancies/999999`). Для `/vacancies/abc` —
  **422**: тип параметра не підійшов, у функцію запит не заходить.
- **409** — `POST` вакансії, пара «назва + компанія» якої (після нормалізації) вже є в базі:
  запит синтаксично коректний, але суперечить стану сховища. Джерело — `ConflictError` із
  репозиторію (`INSERT … ON CONFLICT DO NOTHING RETURNING id` повернув нічого).
- **422** — порушено межі параметрів або схему тіла; поле `loc` вказує місце
  (`["query","limit"]`, `["body","title"]`).
- **503** — будь-який `StorageError` (база заблокована, недоступна, транзакція не вдалася):
  обробник `@app.exception_handler(StorageError)`; у відповіді немає ні трасування, ні тексту
  внутрішньої помилки. 503, а не 500, — щоб клієнт із заняття № 10 повторив запит.

## Архітектура

| Опис вакансії       | Де живе                     | Про що |
|---------------------|-----------------------------|--------|
| `Vacancy`           | `domain/models.py`          | правила коректності, без `id` |
| `VacancyRow`        | `storage/models.py`         | як покласти в таблицю |
| `VacancyRecord`     | `services/read_models.py`   | вакансія + `id` у сховищі (модель читання) |
| `VacancyOut`, `VacancyCreate`, `Page`, `Stats` | `api/schemas.py` | що приймає й віддає HTTP |

- Протокол поділено: конвеєр залежить від `VacancySink` (лише `add_many`), API — від
  `VacancyRepository(VacancySink)` з `count/get/search/count_matching/add_one/top_cities/average_salary`.
- `api/deps.py` — композиційний корінь веб-частини: `get_settings` і `get_engine` кешовані
  на процес (`lru_cache`), `get_session` — одна сесія на запит (коміт / відкат / закриття),
  `Repo = Annotated[VacancyRepository, Depends(get_repository)]`.
- SQLite-двигун створюється з `check_same_thread=False`; безпеку дає окрема сесія на запит.
- Пошук і підрахунок використовують спільну функцію `_filters()`, тож `total` рахується тими
  самими умовами; сортування `ORDER BY id` не дає сторінкам перетинатися.

## Приклади відповідей справжнього сервера (база на 1000 вакансій)

```
$ curl -s http://127.0.0.1:8000/health
{"status":"ok","vacancies":1000}

$ curl -s -X POST http://127.0.0.1:8000/vacancies -H "Content-Type: application/json" \
       -d '{"title":" Lead    PYTHON Developer ","company":"Nova"}'
{"id":1001,"title":"lead python developer","company":"Nova","salary":null,"city":""}

$ curl -s -X POST ... -d '{"title":"lead python developer","company":"Nova"}'     # 409
{"detail":"вакансія «lead python developer» у компанії «Nova» уже існує"}

$ curl -s "http://127.0.0.1:8000/vacancies?city=Львів&min_salary=3000&limit=2"
{"items":[{"id":3,"title":"python developer 4","company":"Company 4","salary":4656,"city":"Львів"},
          {"id":34,"title":"devops engineer 38","company":"Company 38","salary":3411,"city":"Львів"}],
 "total":91,"limit":2,"offset":0}

$ curl -s "http://127.0.0.1:8000/vacancies?limit=0"                               # 422
{"detail":[{"type":"greater_than_equal","loc":["query","limit"],
            "msg":"Input should be greater than or equal to 1",...}]}

$ curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:8000/vacancies?limit=1000"
422
$ curl -s http://127.0.0.1:8000/vacancies/999999                                  # 404
{"detail":"вакансії 999999 не існує"}
```

## Вимірювання: вага сторінки (`python scripts/page_weight.py`, медіана 50 запитів)

| limit | Розмір відповіді | На один запис | Час     |
|-------|------------------|---------------|---------|
| 20    | 1 943 байт       | 97 байт       | 2,59 мс |
| 100   | 9 562 байт       | 96 байт       | 3,38 мс |

Обсяг росте лінійно (~96 байт на вакансію), час — повільніше: більша частина припадає на
накладні витрати запиту. Без межі `le=100` запит `limit=1000000` змусив би сервер зібрати
~96 МБ у пам'яті; з межею він зупиняється з 422 ще до звернення до бази.

## Тести

`tests/api/test_api.py` — 45 перевірок на `TestClient` з підміною `get_session` /
`get_repository` (`dependency_overrides`); `tests/api/test_wiring.py` — 4 тести справжнього
складання без підмін (налаштування з `DB_PATH`, база у `tmp_path`). Усього в проєкті
205 тестів, покриття 100 %.
