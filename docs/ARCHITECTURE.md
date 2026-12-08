# Архитектура PricesAnalyzer

React работает с одного origin и загружает статическую сборку у Go. Публичный API Go выбирает разрешённые внутренние маршруты, валидирует вход, приводит данные к контракту React, собирает обзор и состояние компонентов. Python сохраняет ответственность за предметную логику. Один процесс Python владеет очередью, планировщиком и SQLite. Go не открывает файл базы.

```mermaid
flowchart LR
    Browser[Браузер пользователя и React] -->|HTTP и /api| Go[Go net/http]
    Go -->|Внутренний REST| Python[FastAPI]
    Python --> Store[(SQLite)]
    Python --> Queue[Очередь и планировщик]
    Queue --> Collector[Collector]
    Collector --> Chromium[Playwright и Chromium]
    Chromium --> Site[Каталог поставщика]
    Collector --> OpenCV
    OpenCV --> Ollama[Ollama и Qwen на хосте]
    Python --> Math[Аналитика и прогноз]
    Math --> Store
```

Контейнер Go раздаёт React через SPA fallback для вложенных маршрутов. Vite в разработке проксирует `/api` к Go. Compose публикует только порт Go на loopback. Ollama работает на хосте. Постоянный том SQLite монтирует только Python.

## Сбор из интерфейса

```mermaid
sequenceDiagram
    React->>Go: POST /api/sources/{id}/runs
    Go->>Python: Внутренний POST runs
    Python->>SQLite: Создание pending
    Python-->>Go: 202 с ID
    Go-->>React: 202 и публичный Run
    Python->>Chromium: Открыть страницы, создать PNG
    Python->>Ollama: Изображение и JSON Schema
    Ollama-->>Python: Распознанные карточки
    Python->>SQLite: Сохранение наблюдений
    loop Пока задача выполняется
        React->>Go: GET /api/runs/{id}
        Go->>Python: GET состояние
        Go-->>React: Этап, счётчики и ошибки
    end
    React->>Go: GET /api/offers
```

## Аналитика и прогноз

```mermaid
sequenceDiagram
    React->>Go: GET /api/offers/{id}/forecast
    Go->>Go: Валидация горизонта и окна
    Go->>Python: GET forecast
    Python->>SQLite: Чтение истории предложения
    Python->>Python: Сопоставимый временной ряд и хронологическая оценка
    Python-->>Go: История, прогноз, параметры и метрики
    Go-->>React: Результат с десятичными строками
    React->>React: Построение линий и таблицы
```

Мониторинг использует ту же очередь Python. Выключение планировщика сохраняет ручную проверку. При сбое Ollama React продолжает показывать уже собранные данные. После аварийного перезапуска worker помечает незавершённые работы как ошибочные и освобождает цели мониторинга. Подробности — в [архитектуре backend](../backend/docs/ARCHITECTURE.md).
