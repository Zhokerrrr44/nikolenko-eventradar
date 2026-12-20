# TYPING — типізація ядра домену

## Базова лінія і результат

| Прогін                                   | Конфігурація                 | Помилок |
|------------------------------------------|------------------------------|---------|
| `mypy src` (до заняття)                  | `[tool.mypy]` без strict     | 0 — перевіряються лише анотовані функції, гарантій немає |
| `mypy --strict src tests` (базова лінія) | strict, до виправлень        | **8** у 4 файлах |
| `mypy src tests` (підсумок)              | `strict = true`              | **0** (21 файл) |

Помилки базової лінії:

| Файл                          | Код              | Причина → виправлення |
|-------------------------------|------------------|------------------------|
| `domain/parsing.py:17`        | `no-any-return`  | `int(raw)` з `object` під `# type: ignore[call-overload]` → явні гілки `isinstance` замість глушіння |
| `domain/parsing.py:22`        | `type-arg`       | `dict` → `dict[str, Any]` |
| `sources/json_file.py:8, 14`  | `type-arg`       | `Iterator[dict]` → `Iterator[dict[str, Any]]` з коментарем |
| `services/pipeline.py:23`     | `type-arg`       | `Counter` → `Counter[str]` |
| `services/pipeline.py:36, 41` | `type-arg`       | `dict` → `dict[str, Any]` |
| `tests/test_pipeline.py:41`   | `arg-type`       | `batched()` приймав лише `Iterable[Vacancy]` → узагальнена функція `batched[T]` (PEP 695) |

## Де `Any` лишився свідомо

| Місце | Чому |
|-------|------|
| `sources/json_file.py` — `Iterator[dict[str, Any]]` | `json.loads` повертає значення невідомої структури; вона стає відомою після валідації `VacancyIn` (коментар у коді) |
| `services/pipeline.py` — `parse_all(rows: Iterable[dict[str, Any]])`, `read_any` | вхід етапу розбору — ті самі сирі рядки з межі; на виході вже `Vacancy` |
| `domain/parsing.py` — `row: dict[str, Any]` | допоміжний розбір без pydantic для порівняльного заміру; поля перевіряються `isinstance` |

Далі по конвеєру типи конкретні: `Vacancy`, `PipelineStats`, `Counter[str]`.

## Глушіння

Єдиний `# type: ignore` у проєкті — `tests/domain/test_models.py`, рядок із навмисним
присвоєнням полю frozen-моделі: `# type: ignore[misc]`. Тест перевіряє, що присвоєння падає
під час виконання, тож mypy-помилка тут очікувана. Коментарів без коду правила немає;
`warn_unused_ignores = true` не дасть залишити зайвий.

## Інструменти

- `pyproject.toml`: `strict = true`, `mypy_path = "src"`, плагін `pydantic.mypy`.
- pre-commit: `mirrors-mypy` (rev v1.13.0 — PEP 695 generics підтримуються з mypy 1.12).
- CI: `.github/workflows/ci.yml` — кроки Lint, Type check (`mypy src tests`), Tests.
