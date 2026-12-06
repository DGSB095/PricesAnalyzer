# Архитектура backend

Команда `python -m prices_analyzer.server serve` вызывает `main` в `server/__main__.py`. Она создаёт `Settings`, передаёт их в `create_app` и запускает Uvicorn на loopback. Pydantic читает переменные процесса и `.env` текущего каталога. Параметр CLI `--db` переопределяет путь. Lifespan сначала инициализирует схему через `Store.initialize`, затем запускает `Jobs`. Jobs захватывает файловую блокировку, отмечает прерванные задачи и поднимает обработчик очереди. При выходе фоновые задачи отменяются, блокировка освобождается.

```mermaid
flowchart LR
    Client[HTTP клиент] --> API[FastAPI]
    CLI[CLI] --> Jobs[Jobs]
    API --> Jobs
    Schedule[Планировщик] --> Jobs
    Jobs --> Collector
    Collector --> Chromium[Playwright и Chromium]
    Chromium --> Site[Каталог]
    Collector --> OpenCV
    OpenCV --> Vision[VisionClient]
    Vision --> Ollama[Ollama и Qwen]
    Collector --> Store[Store]
    API --> Store
    Store --> SQLite
    API --> Analytics[Аналитика и прогноз]
    Analytics --> Store
```

`Store.connection` открывает соединение на операцию, включает внешние ключи, завершает транзакцию и закрывает соединение. Синхронные HTTP-обработчики FastAPI выполняет в пуле потоков. Ожидание Playwright и Ollama асинхронное. Один worker обрабатывает задания последовательно. Очередь в памяти ограничена 100 элементами, состояния запусков сохраняются. Частичный уникальный индекс защищает источник от двух активных запусков. Отдельная блокировка защищает базу от второго процесса worker.

## Сбор источника

```mermaid
sequenceDiagram
    Client->>API: POST /api/sources/{id}/runs
    API->>Jobs: submit(source_id)
    Jobs->>Store: create_run
    API-->>Client: 202 и идентификатор
    Jobs->>Collector: run(run_id)
    Collector->>Browser: open, screenshot
    Browser->>Browser: robots.txt, Chromium, OpenCV
    Collector->>VisionClient: recognize(PNG)
    VisionClient->>Ollama: POST /api/chat
    Ollama-->>VisionClient: Структурированный ответ
    VisionClient-->>Collector: Recognition
    Collector->>Browser: Подтверждение ссылки и при необходимости detail
    Collector->>Store: save_observation
    Client->>API: GET /api/runs/{id}
    API-->>Client: Состояние, счётчики и ошибки
```

## Мониторинг

```mermaid
sequenceDiagram
    participant Trigger as API или планировщик
    Trigger->>Jobs: submit_watch(id)
    Jobs->>Store: Захват is_running
    Jobs->>Store: Создание watch_checks
    Jobs->>Collector: run(run_id, offer_ids)
    Collector->>Collector: Прямой URL или ограниченный поиск по артикулу
    Collector->>Store: Новое наблюдение
    Jobs->>Store: Ошибка или успех, next_check_at
    Trigger->>Store: Чтение истории проверок
```

Планировщик каждые `SCHEDULER_INTERVAL` секунд проверяет активные записи с наступившим `next_check_at`. Интервал цели отсчитывается от завершения проверки. Цель может отслеживать одно предложение или предложения связанного логического товара. Целевая цена используется в рекомендациях для сопоставимой валюты. Журнал проверки связывает один запуск мониторинга с несколькими запусками источников.

## Прогноз

```mermaid
sequenceDiagram
    Client->>API: GET /api/offers/{id}/forecast
    API->>Store: history(offer_id)
    API->>Analytics: forecast(history, horizon, method, window)
    Analytics->>Analytics: Выбор сопоставимой группы и последней цены дня
    Analytics->>Forecasting: fit и validate_forecasts
    Forecasting-->>Analytics: Точки, параметры и метрики
    Analytics-->>API: ForecastResult
    API-->>Client: История и прогноз отдельными массивами
```

Подробности есть в [описании парсинга](PARSING.md), [схеме SQLite](database_schema.md) и [математике](forecasting.md).

