# Структура backend

```text
backend/
├── .env.example, .gitignore, pyproject.toml
├── README.md, API_CONTRACT.md
├── data/
│   ├── sample_offers.csv
│   └── invalid_offers.csv
├── docs/
│   ├── ARCHITECTURE.md, PROJECT_STRUCTURE.md, QUICK_START.md
│   ├── database_schema.md, DATABASE_FIELDS.md, PARSING.md
│   ├── forecasting.md, API.md, data_sources.md
│   └── TESTING.md, backend_verification.md, TROUBLESHOOTING.md
├── prices_analyzer/
│   ├── __init__.py, __main__.py, cli.py, config.py
│   ├── models.py, validation.py, database.py, services.py, comparison.py
│   ├── sources/
│   │   └── __init__.py, books_source.py, csv_source.py
│   └── server/
│       ├── __init__.py, __main__.py, api.py, settings.py, schemas.py
│       ├── jobs.py, locking.py, browser.py, collector.py, ai.py, prompts.py
│       ├── normalization.py, search.py, storage.py, migration.py
│       └── analytics.py, forecasting.py, diagnostics.py, demo.py
├── tests/
│   ├── conftest.py
│   ├── fixtures/books_page.html, fixtures/books_broken.html
│   ├── test_books_source.py, test_cli.py, test_comparison.py
│   ├── test_csv_source.py, test_database.py, test_validation.py
│   ├── test_server_analytics.py, test_server_api.py, test_server_browser.py
│   ├── test_server_completion.py, test_server_jobs.py, test_server_navigation_and_training.py
│   └── test_server_parser.py, test_server_storage.py
└── training/
    └── README.md, generate.py, evaluate.py, train_lora.py
```

`pyproject.toml` описывает Python, зависимости, установку setuptools и настройки pytest. `.env.example` — шаблон параметров сервера. `.gitignore` исключает локальный `.env`, браузеры и каталог артефактов. `data` содержит образцы CSV. `docs` содержит руководство. `tests` содержит автоматические проверки и HTML-образцы. Назначение каждого тестовoго файла перечислено в [TESTING.md](TESTING.md).

## Сервер

| Файл | Вход, результат и место вызова |
| --- | --- |
| `__init__.py` | Маркер серверного пакета. |
| `__main__.py` | `main` принимает аргументы CLI, создаёт Settings и вызывает сервер, Store, Jobs, диагностику или demo. |
| `settings.py` | `Settings` валидирует диапазоны и URL, читает .env и переменные процесса. Используется всеми runtime-компонентами. |
| `api.py` | `create_app` принимает Settings и фабрику Jobs, возвращает FastAPI с маршрутами и lifespan. Маршруты читают Store и вызывают Jobs, search и analytics. |
| `schemas.py` | `Card`, `Recognition` для Ollama. `SourceInput`, `WatchInput`, `SearchInput` и модели ответа валидируют HTTP. |
| `jobs.py` | `Jobs.submit`, `submit_watch`, `worker`, `scheduler`, `check_watch` принимают ID, используют Store и Collector, записывают состояние и ошибки. |
| `locking.py` | `WorkerLock` захватывает OS-блокировку файла для пути базы при старте Jobs. |
| `browser.py` | `UrlPolicy`, `Browser` и `match_link` получают URL, DOM и bbox, возвращают страницу, PNG или подтверждённый URL. Вызывает Collector. |
| `collector.py` | `Collector.run` получает ID запуска, вызывает браузер, VisionClient, нормализацию и Store. `merge_detail` сверяет идентичность и сообщает конфликты. |
| `ai.py` | `VisionClient.recognize` принимает PNG и флаг detail, отправляет HTTP и возвращает Recognition. Используется Collector, doctor и средствами оценки. |
| `prompts.py` | Общие инструкции `COMMON`, варианты `CATALOG` и `DETAIL`, читаемые VisionClient. |
| `normalization.py` | `normalize_card`, `normalize_price`, `normalize_url`, `identity_keys` возвращают канонические поля и ключи. Вызываются Collector, Store и миграцией прямо или через сохранение. |
| `storage.py` | `Store.initialize`, `save_observation`, `history`, `watch`, `backup_database` работают с файлами и SQL-транзакциями. Вызываются CLI, API и Collector. |
| `migration.py` | `import_legacy` читает legacy SQLite и переносит строки в отдельный Store с резервной копией. Запускается явно из CLI. |
| `search.py` | `normalized`, `identifier`, `rank_offers` нормализуют текст и ранжируют локальные предложения. Используются поиском API и сверкой идентичности. |
| `analytics.py` | `statistics`, `forecast`, `compare_offers`, `recommendations` принимают историю либо предложения. Возвращают статистику, прогноз или объяснимые рекомендации. |
| `forecasting.py` | `available_methods`, `fit`, `validate_forecasts` принимают временной ряд и даты, возвращают модельные оценки. Вызывает analytics. |
| `diagnostics.py` | `diagnose` проверяет SQLite на чтение, Chromium, Ollama и опционально изображение. Запускается через doctor. |
| `demo.py` | `demo` поднимает локальный каталог и временную базу. `forecast_demo` считает прогнозы по синтетическим рядам. `RecordedModel` — тестовый ответ по явному флагу. |

## Legacy

Команда `python -m prices_analyzer` направляется в legacy CLI. Старая схема содержит suppliers и observations. Серверный запуск идёт через `python -m prices_analyzer.server`. Legacy и сервер могут сосуществовать. Перенос данных описан в [SQLite](database_schema.md).

| Файл | Назначение |
| --- | --- |
| `__init__.py`, `sources/__init__.py` | Инициализация Python-пакетов. |
| `__main__.py`, `cli.py` | Точка входа, `build_parser`, `main` и консольный вывод. |
| `config.py` | BOOKS_URL, ограничения сбора и `database_path`. |
| `models.py` | Product, Supplier, Offer, Observation, Batch, ImportResult, DataError. |
| `validation.py` | `parse_row` превращает входную строку в Observation, `as_row` преобразует обратно. |
| `database.py` | `initialize`, `save`, `history`, `latest` обслуживают старую SQLite-схему. |
| `services.py` | `import_csv`, `import_html`, `collect`, `persist` и `compare_purchase` координируют источники, сравнение и БД. |
| `comparison.py` | `compare` ранжирует сопоставимые предложения по стоимости и ограничениям заказа. |
| `sources/books_source.py` | `collect_books` и `parse_html` получают или читают HTML Books to Scrape через requests и BeautifulSoup. |
| `sources/csv_source.py` | `read_csv` собирает Batch валидных строк и ошибок. |

`training/generate.py` строит семейства синтетической разметки и изображения. `training/evaluate.py` сравнивает модельные карточки с аннотациями, включая режим AdapterModel. `training/train_lora.py` экспортирует аннотации и запускает обучение. Инструменты запускаются отдельно от сервера.

При добавлении HTTP-функции начинайте с api.py, schemas.py и API_CONTRACT.md. Изменения хранения требуют новой версии MIGRATIONS и проверки старой базы. Новые поля парсинга требуют согласованных правок схемы, промпта, нормализации, записи и контрактов. Изменения модели прогноза проходят через forecasting.py, analytics.py и математические проверки.

