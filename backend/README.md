# PricesAnalyzer Backend

Локальный backend собирает предложения из скриншотов веб-каталогов, хранит наблюдения, запускает мониторинг и рассчитывает аналитику и прогнозы. FastAPI принимает запросы и передаёт длительные операции в фоновую очередь. Playwright управляет Chromium, OpenCV обрабатывает PNG, Ollama запускает мультимодальную Qwen, а SQLite хранит данные в одном файле. Legacy CLI отдельно импортирует CSV и HTML и сравнивает закупки.

## Запуск

В PowerShell из корня репозитория:

```powershell
Set-Location backend
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[test]'
& $py -m playwright install chromium
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$env:DATABASE_PATH = 'artifacts/first-run.sqlite3'
& $py -m prices_analyzer.server init-db
& $py -m prices_analyzer.server doctor --probe-model
& $py -m prices_analyzer.server serve
```

Требуется Python ≥3.11. Для визуального сбора запустите Ollama и укажите установленный vision-тег в `OLLAMA_MODEL`. Тег по умолчанию — `qwen3-vl:2b`. Если Chromium установлен в `.browsers`, задайте `PLAYWRIGHT_BROWSERS_PATH` перед запуском. Swagger доступен по `http://127.0.0.1:8000/docs`. Первый сбор Books to Scrape и команды CLI приведены в [быстром старте](docs/QUICK_START.md).

Для обычных тестов выполните `& $py -m pytest -q`. Браузерные тесты включаются через `RUN_BROWSER_TESTS=1`. Локальный сервер рассчитан на один worker для одной базы. Точность сбора зависит от оформления страниц, видимого текста и модели. Доступ ограничивают правила источника и политика URL. Прогноз требует пригодной истории.

## Документация

- [Быстрый старт, первый сбор и прогноз](docs/QUICK_START.md)
- [Архитектура и диаграммы](docs/ARCHITECTURE.md)
- [Структура исходного кода](docs/PROJECT_STRUCTURE.md)
- [SQLite, миграции и SQL](docs/database_schema.md)
- [Парсер и Qwen](docs/PARSING.md)
- [Формулы и оценка прогноза](docs/forecasting.md)
- [Справочник API](docs/API.md) и [контракт для интеграции](API_CONTRACT.md)
- [Тесты](docs/TESTING.md) и [отчёт](docs/backend_verification.md)
- [Диагностика](docs/TROUBLESHOOTING.md)
- [Источники legacy](docs/data_sources.md) и [инструменты LoRA](training/README.md)

