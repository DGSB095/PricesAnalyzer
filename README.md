# PricesAnalyzer

Локальное приложение для сбора товарных предложений, мониторинга цен и остатков, сравнения поставщиков и прогнозирования. В браузере доступны источники, каталог, поиск, история наблюдений, мониторинг, аналитика и состояние компонентов. React обращается к Go через `/api`. Python хранит данные в SQLite, запускает Chromium и обращается к Ollama.

## Запуск на Windows

1. Установите и запустите Docker Desktop с движком Linux-контейнеров. Установите Ollama для Windows и откройте приложение. [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) · [Ollama для Windows](https://ollama.com/download/windows)
2. Откройте PowerShell в корне проекта. Выполните `ollama list` и проверьте `qwen3-vl:2b`. Если Ollama уже работает, её API ответит на `Invoke-RestMethod http://127.0.0.1:11434/api/tags`. Для другого установленного vision-тега укажите `OLLAMA_MODEL` в корневом `.env`.
3. Выполните `docker compose up --build -d` и откройте **http://localhost:8080**. Для запуска с проверками используйте `./start.ps1`. Ключ `-OpenBrowser` открывает сайт после готовности.

Для изменения настроек скопируйте `.env.example` в `.env`. В нём заданы внешний порт, адрес внутреннего API, путь к базе, тайм-ауты, разрешённые домены и лимиты. Первый пример для сбора — `https://books.toscrape.com/`. Поле режима источника выбирает работу по каталогу или также по подробным карточкам. Ограничения страниц и товаров общие для сервера.

Остановка — `./stop.ps1` или `docker compose stop`. Повторный запуск — `docker compose up -d`. После обновления репозитория выполните `docker compose up --build -d`. `./status.ps1` показывает контейнеры и состояние компонентов. Go привязан к loopback, порт Python наружу не публикуется.

## Ollama и сеть

Обычный Compose использует `OLLAMA_URL=http://host.docker.internal:11434`. Страница «Настройки» и `./status.ps1` проверяют доступность именно из Python-контейнера. На проверенном Docker Desktop этот адрес работал с уже запущенной Ollama. Доступность зависит от сети конкретной машины. [Сеть Docker Desktop](https://docs.docker.com/desktop/features/networking/networking-how-tos/)

Если из PowerShell API отвечает, а из контейнера Ollama недоступна, проверьте используемый адрес и выберите [локальный запуск](#локальный-запуск-без-docker) с Ollama на 127.0.0.1. Установка доступной модели, доступ к сети и способность модели распознать кадр проверяются отдельно. Продолжайте использовать историю и прогноз, пока Ollama недоступна.

Разрешённые домены перечисляются JSON-массивом в `ALLOWED_HOSTS`. После изменения перезапустите контейнеры командой `docker compose up -d`. Разрешайте конкретные домены каталогов и необходимых ресурсов. Python проверяет фактические DNS-адреса, robots.txt и запросы браузера. Для перенаправляющихся URL укажите конечный разрешённый адрес. В проверенной сети Books to Scrape разрешался в непубличный адрес, поэтому прямой сбор был остановлен. Реальная Qwen проверена на локальной копии страниц учебного сайта. Точность детальных полей зависит от видимой разметки и модели.

## Данные, копирование и восстановление

Docker хранит базу `/data/analyzer.sqlite3` в именованном томе `pricesanalyzer_prices-data`. Источники, предложения, наблюдения, мониторинг и результаты задач переживают остановку и обновление. Существующая локальная SQLite-база переносится через резервную копию. Схему обновляет Python при запуске. Для SQLite из старого CLI сначала используйте [импорт legacy](backend/docs/database_schema.md).

С работающим приложением создайте согласованную копию через SQLite Backup API.

```powershell
$backup = (docker compose exec -T backend python -m prices_analyzer.server backup /data/analyzer.sqlite3 | Select-Object -Last 1).Trim()
docker compose cp "backend:$backup" ./pricesanalyzer-backup.sqlite3
```

Если настроен другой `DATABASE_PATH`, передайте его в backup. Храните копию отдельно от тома. Для восстановления остановите приложение, сохраните копию повреждённой или текущей базы и используйте **новый путь** внутри того же тома. Следующий пример ждёт рядом файл `pricesanalyzer-backup.sqlite3`.

```powershell
docker compose stop
$restoreDir = (Get-Location).Path
$mount = "${restoreDir}:/restore:ro"
@'
import sqlite3
from pathlib import Path

destination = Path("/data/restored.sqlite3")
if destination.exists():
    raise SystemExit("Restore file exists")
with sqlite3.connect("file:/restore/pricesanalyzer-backup.sqlite3?mode=ro&immutable=1", uri=True) as source:
    if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit("Backup integrity check failed")
    with sqlite3.connect(destination) as target:
        source.backup(target)
'@ | docker compose run --rm --no-deps -T -v $mount backend python -
```

После успешного восстановления задайте `DATABASE_PATH=/data/restored.sqlite3` в `.env` и выполните `docker compose up -d`. Конфигурация сохраняет предыдущий файл. Команды `docker compose down -v`, `docker volume rm` и очистка неиспользуемых томов могут удалить постоянные данные. Для обычной остановки используйте `stop`.

## Демонстрация

`./start.ps1 -Demo` запускает отдельный проект `pricesanalyzer-demo`, адрес **http://localhost:8081**, отдельный том и файл `demo.sqlite3`. В нём создаются 150 синтетических дневных наблюдений с явной пометкой. Повторный запуск добавляет пропущенные дни до текущей даты UTC. В разделе «Аналитика» выберите учебный товар, метод «Сравнить методы» и горизонт. Обычный рабочий том не получает синтетических строк. Books to Scrape можно добавить в этой демонстрационной базе для реального распознавания. Такой источник будет иметь своё имя и свою историю. Остановка — `./stop.ps1 -Demo`, проверка — `./status.ps1 -Demo`.

## Локальный запуск без Docker

Понадобятся Python 3.11+, Go 1.23+ и поддерживаемая версия Node.js из `frontend/package.json`. Для свежего окружения используйте [инструкцию Python и Chromium](backend/docs/QUICK_START.md). Запустите Ollama на хосте. Выполните команды в отдельных терминалах, начиная каждый из корня проекта.

**Терминал Python**

```powershell
Set-Location backend
$env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path .browsers).Path
$env:DATABASE_PATH = 'artifacts/local-app.sqlite3'
$env:OLLAMA_URL = 'http://127.0.0.1:11434'
$env:MONITORING_ENABLED = 'true'
.\.venv\Scripts\python.exe -m prices_analyzer.server serve --port 8000
```

**Терминал Go**

```powershell
Set-Location server
$env:PYTHON_BACKEND_URL = 'http://127.0.0.1:8000'
go run ./cmd/server
```

**Терминал React для разработки**

```powershell
Set-Location frontend
npm ci
npm run dev
```

Откройте адрес Vite из терминала. Запросы `/api` уходят из Vite на Go. Для локального production-интерфейса выполните `npm run build` и откройте Go на порт 8080. Go использует `frontend/dist`, если запущен из `server`. Технический API Python на 8000 предназначен для локальной диагностики.

## Документация

- [Руководство пользователя](USER_GUIDE.md)
- [Архитектура приложения](docs/ARCHITECTURE.md)
- [Публичный Go API](server/README.md)
- [Frontend](frontend/README.md)
- [Python backend](backend/README.md)
- [Отчёт интеграции](docs/INTEGRATION_REPORT.md)
