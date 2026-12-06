# Тестирование

Из `backend` в PowerShell:

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip check
& $py -m pytest -q
$env:RUN_BROWSER_TESTS = '1'
$env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path .browsers).Path
& $py -m pytest -q
& $py -m pytest tests/test_server_browser.py tests/test_server_navigation_and_training.py -q
& $py -m prices_analyzer.server doctor --probe-model
& $py -m prices_analyzer.server demo
& $py -m prices_analyzer.server forecast-demo
```

Строка для `PLAYWRIGHT_BROWSERS_PATH` нужна при установке в `.browsers`. Для установки в стандартный каталог браузера её можно пропустить. `pytest -k имя` выбирает тесты по имени. `doctor --probe-model` выполняет запрос с изображением. `demo` использует локальный синтетический каталог и настоящую модель. Только `demo --fixture-model` подставляет подготовленное распознавание.

| Файл в `tests` | Что проверяет |
| --- | --- |
| `conftest.py` | Общие записи legacy и пути фикстур |
| `test_validation.py` | Точные числа, неизвестные и недопустимые поля |
| `test_csv_source.py` | BOM, кириллица, заголовки и ошибки CSV |
| `test_books_source.py` | Legacy HTML, цены, ссылки, лимиты страниц и повторы запросов |
| `test_database.py` | Legacy SQLite, транзакции, история и идемпотентность |
| `test_comparison.py` | Точная стоимость, ограничения доставки и группировка |
| `test_cli.py` | CLI legacy, коды возврата и изоляция demo |
| `test_server_parser.py` | Нормализация, объединение, схема ответа, тайм-аут и политика URL |
| `test_server_storage.py` | SQLite сервера, история, ключи, дубли и импорт |
| `test_server_jobs.py` | Worker-lock, ручная очередь, расписание, восстановление после остановки |
| `test_server_api.py` | HTTP-контракт через FastAPI TestClient |
| `test_server_analytics.py` | Остатки, статистика, группы, прогноз и пропуски |
| `test_server_completion.py` | Математика, метрики, миграция, поиск и автоматический мониторинг |
| `test_server_browser.py` | HTTP-каталог, настоящий Chromium, PNG, detail, SQLite и мониторинг |
| `test_server_navigation_and_training.py` | Кнопки навигации, прокрутка detail и генератор датасета |

Unit-тест проверяет отдельную формулу или чистую функцию. Интеграционный тест соединяет компоненты, например SQLite и FastAPI. Сквозная проверка внешнего каталога включает реальный HTTP-сервер, браузер, модель, SQLite и чтение по API. Браузерные pytest-тесты включаются отдельно и используют подготовленные ответы. Результаты реальной модели и браузерных тестов учитываются отдельно в [отчёте](backend_verification.md).

