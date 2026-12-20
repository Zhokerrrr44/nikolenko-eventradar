# TESTING — автоматизовані тести JobRadar

## Як запускати

```bash
pip install -e ".[dev]"
pytest                      # усі тести + покриття (поріг 70 % у pyproject.toml)
pytest tests/domain         # лише домен
pytest -k schemas           # за назвою
pytest --lf                 # лише ті, що впали минулого разу
```

Налаштування — `[tool.pytest.ini_options]` і `[tool.coverage.*]` у `pyproject.toml`:
`--cov=src/jobradar --cov-report=term-missing --cov-fail-under=70`.

## Що покрито

| Рівень      | Файли                                                         | Що перевіряється |
|-------------|---------------------------------------------------------------|------------------|
| Домен       | `tests/domain/test_models.py`, `test_text.py`                 | інваріанти `Vacancy` (параметризовано, з `match`), `key`, незмінність, злиття в множині, `is_senior_level` і `salary_band` на межах 1499/1500, 2999/3000; нормалізація назв, `parse_salary`, `to_vacancy` |
| Межа        | `tests/services/test_schemas.py`                              | приведення зарплати, аліас `location`, нормалізація, відхилення битих полів (перевірка `loc`), ледачість `parse_all` на нескінченному генераторі |
| Сервіси     | `tests/services/test_pipeline.py`, `test_stages.py`, `test_logging.py`, `test_parse_all.py` | еталонний набір `rows` → 4 / 1 / 1 / 2; дублікати між джерелами; агрегати; журнал (`caplog`), обгорнуті помилки з `__cause__`, маскування секретів |
| Адаптери    | `tests/sources/test_jsonl.py`, `test_json_array.py`, `test_csv.py` | биті рядки пропускаються й логуються, відсутній файл → `SourceError`, невалідний JSON / не масив |
| Наскрізні   | `tests/test_cli.py`, `tests/test_characterization.py`         | вивід підсумку (`capsys`), код виходу 1, `--preview`, `--batch-size`, два джерела, пріоритет `--log-level` > `LOG_LEVEL` > `.env` |

Спільні фікстури (`row`, `rows`, `jsonl_file`) і підставне джерело `FakeSource` — у
`tests/conftest.py`; жоден тестовий модуль не імпортує інший. Тимчасові файли — лише в
`tmp_path`, зміни середовища й `sys.argv` — лише через `monkeypatch`.

## Покриття до й після

| Момент                     | Тестів | Покриття |
|----------------------------|--------|----------|
| початок заняття            | 28     | 63 % (cli.py 0 %, csv_file.py 0 %, logging_setup.py 0 %) |
| кінець заняття             | 102    | 100 %    |

## TDD

Ознака `is_senior_level` у проєкті вже існувала з заняття № 5, тому цикл «червоний — зелений —
рефакторинг» застосовано до нової поведінки `Vacancy.salary_band`:

1. Червоний: параметризований тест на 7 значень — `7 failed` з
   `AttributeError: 'Vacancy' object has no attribute 'salary_band'`.
2. Зелений: найпростіша реалізація з порогами `MIDDLE_THRESHOLD = 1500`, `SENIOR_THRESHOLD = 3000` —
   `21 passed`.

## Експеримент із навмисною помилкою (крок 6)

У `cli.py` рядок `setup(args.log_level or settings.log_level)` замінено на
`setup(settings.log_level or args.log_level)`. Помилка реальна — прапорець `--log-level` більше
ні на що не впливає, — але **усі 100 тестів лишилися зеленими при покритті 100 %**: рядок
виконувався, проте жоден `assert` не перевіряв його результат.

Додано тести `test_flag_beats_environment` і `test_environment_beats_env_file`. На зіпсованому
коді перший падає: `AssertionError: assert ['ERROR'] == ['DEBUG']` (`1 failed, 101 passed`);
після відновлення рядка — `102 passed`.

**Висновок.** Покриття показує, чого точно не перевірено, і мовчить про те, що перевірено
погано. Тому поріг 70 % — нижня межа гігієни, а не мета; якість тестів перевіряє рецензент:
тести мають падати, коли код справді зламаний.
