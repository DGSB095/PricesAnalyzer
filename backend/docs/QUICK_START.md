# Быстрый запуск на Windows

Откройте PowerShell в корне репозитория и выполните:

```powershell
Set-Location backend
python --version
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[test]'
& $py -m pip check
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) '.browsers'
& $py -m playwright install chromium
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Требуется Python ≥3.11. pip устанавливает пакет и тестовые зависимости. Playwright создаёт .browsers. Путь задаётся в каждом терминале с нестандартной установкой Chromium. Python из venv вызывается напрямую.

Запустите приложение Ollama или, если API недоступен, выполните ollama serve в отдельном терминале. Проверьте модель и создайте отдельную базу:

```powershell
ollama list
Invoke-RestMethod http://127.0.0.1:11434/api/version
(Invoke-RestMethod http://127.0.0.1:11434/api/tags).models | Select-Object name
$env:OLLAMA_MODEL = 'qwen3-vl:2b'
$env:DATABASE_PATH = 'artifacts/books-first-run.sqlite3'
& $py -m prices_analyzer.server init-db
& $py -m prices_analyzer.server doctor --probe-model
```

Подставьте точный тег из списка. Если ollama отсутствует в PATH, найдите путь из (Get-Process ollama | Select-Object -First 1).Path и вызовите его оператором &. init-db печатает путь и версию схемы. doctor проверяет SQLite, Chromium и Ollama. При model_verified=false посмотрите ollama_error.

## Первый сбор Books to Scrape

В том же терминале запустите сервер:

```powershell
$env:ALLOWED_HOSTS = '["books.toscrape.com"]'
$env:MAX_PRODUCTS = '6'
$env:MAX_PAGES = '2'
$env:MAX_DETAIL_PAGES = '6'
$env:MAX_SCREENSHOTS = '22'
& $py -m prices_analyzer.server serve --port 8000
```

Uvicorn сообщает об успешном запуске. Swagger доступен по http://127.0.0.1:8000/docs. Второй терминал:

```powershell
$api = 'http://127.0.0.1:8000/api'
$catalog = 'https://books.toscrape.com/'
$sources = Invoke-RestMethod "$api/sources"
$source = $sources | Where-Object url -EQ $catalog | Select-Object -First 1
if (-not $source) {
    $source = Invoke-RestMethod "$api/sources" -Method Post -ContentType application/json -Body (
        @{name='Books to Scrape'; url=$catalog; mode='extended'} | ConvertTo-Json
    )
}
function Invoke-SourceRun {
    $run = Invoke-RestMethod "$api/sources/$($source.id)/runs" -Method Post
    Write-Host "Run $($run.id)"
    do {
        Start-Sleep -Seconds 3
        $status = Invoke-RestMethod "$api/runs/$($run.id)"
        Write-Host "$($status.status) offers=$($status.products_found)"
    } while ($status.status -in @('pending','running'))
    $status
}
$status = Invoke-SourceRun
$status.errors
$offers = Invoke-RestMethod "$api/offers?source_id=$($source.id)"
$offers | Select-Object name,price,currency,article,description,quantity,availability_status,product_url
$offer = $offers | Where-Object product_url | Select-Object -First 1
if ($offer) {
    Start-Process $offer.product_url
    Invoke-RestMethod "$api/products/$($offer.product_id)"
    Invoke-RestMethod "$api/offers/$($offer.id)/history"
}
```

Для повтора используйте $status = Invoke-SourceRun. Получите историю по UUID того же предложения. Для чтения непосредственно из SQLite выполните из backend в новом PowerShell:

```powershell
@'
import sqlite3
from pathlib import Path

uri = Path("artifacts/books-first-run.sqlite3").resolve().as_uri() + "?mode=ro"
with sqlite3.connect(uri, uri=True) as db:
    print(db.execute("PRAGMA integrity_check").fetchall())
    print(db.execute("SELECT name,price,quantity FROM offers").fetchall())
'@ | .\.venv\Scripts\python.exe -
```

Ожидается результат проверки ok и список строк с названием, ценой и количеством. Неизвестные значения отображаются в Python как None.

```powershell
if ($offer) {
    $watch = Invoke-RestMethod "$api/watchlist" -Method Post -ContentType application/json -Body (
        @{offer_id=$offer.id; monitoring_interval=3600} | ConvertTo-Json
    )
    Invoke-RestMethod "$api/watchlist/$($watch.id)/check" -Method Post
    Invoke-RestMethod "$api/watchlist/$($watch.id)/history"
}
```

Повторите GET истории после завершения проверки. Для автоматического мониторинга задайте MONITORING_ENABLED=true перед запуском. Если сбор пуст, изучите ошибки задачи и [диагностику](TROUBLESHOOTING.md).

## Swagger и CLI

В Swagger нажмите Try it out, затем Execute. В POST sources передайте name, URL и mode=extended. Из ответа скопируйте id в POST sources/{source_id}/runs. ID ответа используйте в GET runs/{run_id}, пока состояние не станет конечным. Затем откройте GET offers, GET offers/{offer_id}/history и POST watchlist.

Для CLI остановите сервер Ctrl+C перед работой с той же базой. Для отдельной базы и нового источника:

```powershell
$env:DATABASE_PATH = 'artifacts/books-cli.sqlite3'
$source = & $py -m prices_analyzer.server add-source 'Books CLI' 'https://books.toscrape.com/' --mode extended | ConvertFrom-Json
& $py -m prices_analyzer.server run $source.id
$items = & $py -m prices_analyzer.server offers | ConvertFrom-Json
$item = $items | Select-Object -First 1
if ($item) {
    & $py -m prices_analyzer.server history $item.id
    $watch = & $py -m prices_analyzer.server watch $item.id --interval 3600 | ConvertFrom-Json
    & $py -m prices_analyzer.server check $watch.id
}
```

В другом разрешённом каталоге добавьте его домен в ALLOWED_HOSTS и передайте его URL. Для другого дизайна есть встроенный локальный каталог в команде demo. Авторизация, CAPTCHA и запрет robots.txt останавливают сбор. Нестандартные цены, ссылки и навигация снижают полноту.

Для примера настройки учебного каталога Web Scraper используйте `$env:ALLOWED_HOSTS = '["webscraper.io"]'` перед запуском. В новый источник передайте URL `https://webscraper.io/test-sites/e-commerce/static`, режим basic и небольшой лимит. Правила учебных разделов различаются. Проверьте robots.txt для конкретного пути. Этот пример конфигурации не входит в сквозные результаты отчёта. [Учебный каталог](https://webscraper.io/test-sites/e-commerce/static) · [robots.txt](https://webscraper.io/robots.txt)

## Демонстрация прогнозирования

После первого сбора обычно доступна одна дата. Для прогноза нужны несколько дней с ценами и достаточная календарная длительность. Используйте отдельные шесть синтетических рядов по 150 дней:

```powershell
$demo = & $py -m prices_analyzer.server forecast-demo | ConvertFrom-Json
$demo.scenarios.rising.statistics
$demo.scenarios.rising.forecast.forecasts | Select-Object method, metrics
$methods = 'naive','moving_average','weighted_moving_average','linear_regression','exponential_smoothing','holt','auto','all'
if ($offer) {
    Invoke-RestMethod "$api/offers/$($offer.id)/history"
    Invoke-RestMethod "$api/offers/$($offer.id)/analytics"
    foreach ($method in $methods) {
        Invoke-RestMethod "$api/offers/$($offer.id)/forecast?horizon=7&method=$method"
    }
}
```

В CLI доступны analytics OFFER_ID и forecast OFFER_ID --method all --horizon 7. Формулы, результаты и интерпретация описаны в [прогнозировании](forecasting.md). В Linux/macOS используйте python3 -m venv .venv, .venv/bin/python и export для переменных.

