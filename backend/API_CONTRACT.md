# API PricesAnalyzer 0.2

Реализованный локальный REST API; основной контракт дальнейшей интеграции.
Base URL: `http://127.0.0.1:8000/api`. Swagger `/docs`, OpenAPI `/openapi.json`.
Все тела JSON, кроме успешного DELETE (204). Поля — snake_case.
React в этой задаче не менялся и с API не соединён.

## Маршруты

Методы, параметры, успешные статусы и ссылки на обработчики перечислены в [справочнике API](docs/API.md).

Списки возвращаются массивами. Для limit допустимо 1–1000; offset неотрицательный.
История предложения возвращается целиком по умолчанию. Можно передать limit и offset.
Сортировка и диапазон цен будущего frontend могут работать локально по полученным предложениям;
полноценные серверные фильтры диапазона и сортировки пока не реализованы.

## Источник

POST/PATCH: обязательны name и url, опциональны is_active=true, mode=extended.
PATCH в MVP принимает всю редактируемую форму, не произвольный частичный набор полей.

```json
{"name":"Books demo","url":"https://books.toscrape.com/","mode":"basic","is_active":true}
```

Ответ включает id, name, url, domain, parser_type, mode, is_active, created_at, updated_at,
last_parsed_at. GET списка добавляет вычисляемый product_count и last_status.
Количество товаров не хранится в sources. `last_status=null` означает отсутствие запусков.
Источник во время запуска нельзя редактировать. DELETE выключает его, не удаляет историю.

## Предложение и история

`products` — логические товары. Строки каталога поставщиков находятся в `offers`.

```json
{
    "id":"offer-uuid",
    "product_id":"product-uuid",
    "source_id":"source-uuid",
    "name":"Office paper A4",
    "manufacturer":null,
    "old_price":null,
    "discount_percent":null,
    "delivery_cost":null,
    "article":"PAPER-A4",
    "description":null,
    "external_id":null,
    "product_url":"https://example.com/paper",
    "image_url":null,
    "price":"349.00",
    "currency":"RUB",
    "quantity":null,
    "availability_status":"in_stock",
    "price_unit":"pcs",
    "minimum_order_quantity":null,
    "price_observed_at":"2026-12-04T20:00:00.000000+00:00",
    "created_at":"2026-12-04T20:00:00.000000+00:00",
    "updated_at":"2026-12-04T20:00:00.000000+00:00",
    "last_seen_at":"2026-12-04T20:00:00.000000+00:00"
}
```

Пример иллюстрирует типы, не реальные собранные данные. Цена/количества — decimal strings или null.
name, currency, price_unit и остальные извлекаемые поля могут быть null. UUID непрозрачны.
availability_status — in_stock/out_of_stock/null; отсутствие товара в одном запуске не меняет статус.

История содержит id, offer_id, parsing_run_id, price, currency, quantity,
availability_status, price_unit, minimum_order_quantity, old_price, discount_percent, delivery_cost, price_kind, raw_price,
observed_at и provenance (JSON-текст с происхождением и конфликтами).
`offers.price` может быть старее последнего наблюдения; ориентируйтесь на price_observed_at.
NULL в истории нельзя превращать в 0 или скрыто заполнять последней известной ценой.

## Запуск

Run: id, source_id, status, started_at, finished_at, pages_processed, products_found,
products_created, products_updated, errors_count, error_message.
Статусы: pending, running, completed, partial, failed, cancelled.
Длительность вычисляется из started_at/finished_at; время включает ожидание в очереди.
products_found — число сохранённых уникальных предложений, не обещание полного охвата сайта.
Лимиты ограничивают объём сканирования; completed означает отсутствие ошибок в выполненном объёме.

GET `/runs/{id}` также возвращает errors: id, parsing_run_id, page_url, stage, error_type,
message, created_at. Этапы включают open/detail_open, screenshot, recognition, normalization, save.

## Мониторинг

POST/PUT тела:

```json
{
    "offer_id":"offer-uuid",
    "product_id":null,
    "target_price":"300.00",
    "target_currency":"RUB",
    "monitoring_interval":3600,
    "is_active":true
}
```

Указать ровно одну цель. product_id отслеживает связанные предложения всех источников.
Интервал — 60–31536000 секунд. При target_price обязательна target_currency.
Ответ добавляет id, created_at, last_checked_at, next_check_at, is_running, last_error.
Ошибочная проверка также обновляет время следующей попытки; история не удаляется.
При отсутствии detail URL выполняется ограниченный поиск по точному артикулу в стартовом каталоге.
Неоднозначный результат доступен как ошибка в истории проверок. Ручная проверка не требует
включённого планировщика. product_id может включать предложения нескольких источников.


## Поиск

POST /searches принимает name, необязательные article, manufacturer и description,
список source_ids от 1 до 10 и scan_if_empty (по умолчанию false).
При scan_if_empty=true отсутствие локальных кандидатов ставит ограниченные запуски
по активным разрешённым источникам. GET /searches/{id} возвращает актуальные результаты,
до 100 предложений, их offer_id, relevance и reasons. Relevance — эвристический балл,
а не вероятность совпадения. Точные артикул и производитель приоритетны. Предложение
можно передать как offer_id в POST /watchlist. Статусы задачи pending, completed, partial, failed.

## Аналитика и прогноз

GET /offers/{id}/analytics принимает start/end с часовым поясом, currency и unit.
Помимо прежних полей возвращаются history_days, previous_change, period_changes
с ключами 7/30/90, standard_deviation, volatility, quantity и message.
В quantity включены current/minimum/maximum/change, observation_count, unit и message.

GET /offers/{id}/forecast принимает horizon=7/14/30, window=1..30 и method.
Методы auto, all, naive, moving_average, weighted_moving_average, linear_regression,
exponential_smoothing, holt. Для смешанной истории выберите currency и unit.
Старые ключи forecast и method сохранены. history и forecasts разделены. Каждый элемент
forecasts содержит параметры, даты/цены, число наблюдений, горизонт, оценку и ограничения.
unavailable_methods объясняет недоступность, selection_reason описывает выбор auto.
При недостатке данных HTTP 200 возвращает пустой прогноз и message. MAE/MSE/RMSE,
MAPE/SMAPE рассчитываются на одинаковых датах и горизонте. Подробности в
[описании методов](docs/forecasting.md).

/recommendations принимает currency/unit и возвращает коды и математические основания.
При запросе /products/{id}/comparison?quantity=10 полная стоимость сравнивается по отдельно
сопоставимым группам. Предложения требуют известной доставки, остатка и минимальной партии.
Цена, старая цена, скидка и доставка представлены десятичными строками. Производитель,
старая цена, скидка и доставка допускают NULL.

## Ошибки и интеграция с React

404 — неизвестный ID; 409 — конфликт уникальности/повторный активный запуск;
422 — валидация, запрещённый URL, неподходящие параметры или недоступное действие;
ошибки сбора после HTTP 202 доступны в Run. Фоновая ошибка не подменяется демоданными.
Тексты исключений не следует показывать как HTML.

Для последующей интеграции необходимо:

1. Переключить каталог frontend с `/products` на `/offers`, сохранив различие логического товара и предложения.
2. Преобразовать snake_case в текущие TypeScript DTO либо обновить DTO отдельно.
3. Разрешить null для цены, названия, валюты/единицы; график строить только по точным сопоставимым ценам.
4. Decimal quantity не превращать в 0 при null; безопасное преобразование для отображения — задача адаптера.
5. Сопоставить статусы: completed→success, failed→error; partial и cancelled отобразить явно.
6. Изменить подтверждение удаления источника: сервер отключает его и сохраняет историю.
7. Передать реальные DTO мониторинга, прогнозов и сравнения; не создавать их на клиенте.
8. Добавить согласованный CORS либо общий origin и провести отдельные end-to-end тесты.

## Проверка готовности и потребности React

GET /health читает SQLite и сообщает статус worker и планировщика. Поле model_verified в этом ответе всегда false. Для действительной проверки изображения используйте CLI doctor --probe-model. GET /overview считает активные источники, все предложения и запуски со статусом completed, а также возвращает до пяти последних предложений.

Клиент из frontend/src/api/client.ts использует VITE_API_URL и тайм-аут 15 секунд, поэтому он может принимать быстрый ответ постановки задачи и опрашивать её статус. API сервера отличается от frontend/API_PROPOSAL.md обозначением статусов, nullable-полями, разделением товаров и предложений и фактическими маршрутами. Локальный сервер не настроен на CORS для другого origin. Подробный исполняемый сценарий приведён в [быстром старте](docs/QUICK_START.md).