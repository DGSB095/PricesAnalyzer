# Справочник HTTP API

Базовый адрес `http://127.0.0.1:8000/api`. Swagger находится на `/docs`, ReDoc на `/redoc`, схема на `/openapi.json` от корня сервера. Каждый параметр в фигурных скобках — ID из ответа связанного ресурса. Таблица описывает пример маршрута и форму результата. JSON-поля, пограничные случаи и DTO интеграции приведены в [API_CONTRACT.md](../API_CONTRACT.md).

| Метод | Путь | Вход после пути | Успех | Ответ | Обработчик |
| --- | --- | --- | --- | --- | --- |
| GET | `/health` | — | 200 | {status, model, model_verified, schema_version, worker_running, scheduler_enabled, scheduler_running} | [health](../prices_analyzer/server/api.py#L78) |
| GET | `/sources` | — | 200 | [Source с product_count и last_status] | [sources](../prices_analyzer/server/api.py#L100) |
| POST | `/sources` | SourceInput | 201 | Source | [add_source](../prices_analyzer/server/api.py#L111) |
| GET | `/sources/{source_id}` | — | 200 | Source | [get_source](../prices_analyzer/server/api.py#L120) |
| PATCH | `/sources/{source_id}` | SourceInput целиком | 200 | Source | [edit_source](../prices_analyzer/server/api.py#L128) |
| DELETE | `/sources/{source_id}` | — | 204 | Без тела | [disable_source](../prices_analyzer/server/api.py#L133) |
| POST | `/sources/{source_id}/runs` | — | 202 | Run со статусом pending | [run_source](../prices_analyzer/server/api.py#L143) |
| GET | `/runs` | limit, offset | 200 | [Run] | [runs](../prices_analyzer/server/api.py#L149) |
| GET | `/runs/{run_id}` | — | 200 | Run с errors | [run_details](../prices_analyzer/server/api.py#L160) |
| GET | `/products` | limit, offset | 200 | [Product] | [products](../prices_analyzer/server/api.py#L168) |
| GET | `/products/{product_id}` | — | 200 | Product с offers | [product](../prices_analyzer/server/api.py#L175) |
| GET | `/products/{product_id}/comparison` | quantity > 0 | 200 | {offers, comparable_groups, requested_quantity, order_totals, warning} | [comparison](../prices_analyzer/server/api.py#L183) |
| GET | `/offers` | source_id, query, availability, currency, limit, offset | 200 | [Offer с source_name] | [offers](../prices_analyzer/server/api.py#L195) |
| GET | `/offers/{offer_id}` | — | 200 | Offer | [offer](../prices_analyzer/server/api.py#L222) |
| PATCH | `/offers/{offer_id}/product` | {product_id} | 200 | Offer | [link_product](../prices_analyzer/server/api.py#L226) |
| GET | `/offers/{offer_id}/history` | limit (по умолчанию весь ряд), offset | 200 | [Observation] | [history](../prices_analyzer/server/api.py#L236) |
| GET | `/offers/{offer_id}/analytics` | start, end, currency, unit | 200 | Статистика цены и quantity | [statistics](../prices_analyzer/server/api.py#L250) |
| GET | `/offers/{offer_id}/forecast` | horizon, method, window, currency, unit | 200 | ForecastResult | [forecast](../prices_analyzer/server/api.py#L271) |
| GET | `/offers/{offer_id}/recommendations` | currency, unit | 200 | [{code, message, basis?}] | [recommendations](../prices_analyzer/server/api.py#L290) |
| GET | `/watchlist` | — | 200 | [Watch] | [watches](../prices_analyzer/server/api.py#L344) |
| POST | `/watchlist` | WatchInput | 201 | Watch | [add_watch](../prices_analyzer/server/api.py#L348) |
| PUT | `/watchlist/{watch_id}` | WatchInput | 200 | Watch | [edit_watch](../prices_analyzer/server/api.py#L352) |
| DELETE | `/watchlist/{watch_id}` | — | 204 | Без тела | [remove_watch](../prices_analyzer/server/api.py#L356) |
| POST | `/watchlist/{watch_id}/check` | — | 202 | Watch с is_running=1 | [check_watch](../prices_analyzer/server/api.py#L368) |
| POST | `/monitoring/check` | — | 202 | {submitted, skipped} | [check_all](../prices_analyzer/server/api.py#L372) |
| GET | `/watchlist/{watch_id}/history` | limit, offset | 200 | [{id, watch_id, started_at, finished_at, error, runs}] | [watch_history](../prices_analyzer/server/api.py#L382) |
| POST | `/searches` | SearchInput | 202 | SearchResult | [create_search](../prices_analyzer/server/api.py#L442) |
| GET | `/searches/{search_id}` | — | 200 | SearchResult | [get_search](../prices_analyzer/server/api.py#L410) |
| GET | `/products/{product_id}/candidates` | — | 200 | [{offer_id, offer, relevance, reasons}] | [product_candidates](../prices_analyzer/server/api.py#L473) |
| GET | `/overview` | — | 200 | {sources, offers, successful_runs, last_updated_at, recent_offers} | [overview](../prices_analyzer/server/api.py#L490) |

Для limit диапазон 1–1000, значение по умолчанию 100 в списках с пагинацией. offset начинается с 0. Query в offers фильтрует название. Даты analytics — ISO 8601 с часовым поясом. Прогноз принимает horizon 7, 14 или 30, window 1–30 и method из [списка методов](forecasting.md). Price, quantity и другие точные числа передаются строками или null.

## Запросы с JSON

| Модель | Пример тела |
| --- | --- |
| SourceInput | `{"name":"Books","url":"https://books.toscrape.com/","mode":"extended","is_active":true}` |
| WatchInput | `{"offer_id":"<id предложения>","target_price":"50","target_currency":"GBP","monitoring_interval":3600,"is_active":true}` |
| SearchInput | `{"name":"Sharp Objects","source_ids":["<id источника>"],"scan_if_empty":false}` |
| ProductLink | `{"product_id":"<id товара>"}` |

### Запуск и проверка

```http
POST /api/sources/{source_id}/runs
GET /api/runs/{run_id}
GET /api/offers?source_id={source_id}
```

Первая операция возвращает 202 и Run. Короткий пример полей ответа `{"id":"<run_id>","status":"pending","products_found":0,"errors_count":0}`. Во втором ответе есть errors. Опрашивайте статус с паузой до completed, partial, failed или cancelled. Для поиска аналогичная последовательность POST searches → GET searches/{search_id}. У локального поиска без сканирования результат может быть сразу completed и содержать results.

### История, прогноз, сравнение

```http
GET /api/products/{product_id}/comparison?quantity=2
GET /api/offers/{offer_id}/history?limit=100
GET /api/offers/{offer_id}/analytics?currency=GBP
GET /api/offers/{offer_id}/forecast?horizon=14&method=all
GET /api/offers/{offer_id}/recommendations
```

Пример точки истории `{"observed_at":"2026-12-06T09:00:00+00:00","price":"51.77","currency":"GBP","quantity":null,"price_kind":"exact"}`. Для графика точных цен выбирайте одинаковую валюту и единицу. Прогноз возвращает `history`, выбранную линию `forecast` и при method=all модельные линии `forecasts`. Каждая точка прогноза содержит date и price. Для короткой истории сервер отвечает 200 с пустыми линиями и message.

### Мониторинг

```http
POST /api/watchlist
POST /api/watchlist/{watch_id}/check
GET /api/watchlist/{watch_id}/history
GET /api/offers/{offer_id}/history
```

Пример принятой проверки `{"id":"<watch_id>","is_running":1,"last_error":null}`. История показывает завершение и связанные Run. Для целой группы передайте product_id вместо offer_id. Повторный запуск активной проверки получает 422. Дубли watchlist и активного сбора одного источника получают 409. 404 означает неизвестный ресурс. 422 также возвращается при недопустимых данных или запрещённом адресе. В ошибке `detail` может быть строкой или массивом ошибок полей. Частичные результаты и транспортные ошибки парсинга хранятся в Run после отправки 202.

Примеры приведены с условными ID и сокращёнными JSON-полями. Исполняемый сценарий с подстановкой ID из ответов есть в [быстром старте](QUICK_START.md).

## Дополнительные примеры ответов

Подставьте ID из предыдущего ответа вместо s1, r1, p1, o1, w1 и q1. В примерах оставлены поля, нужные для понимания соответствующего запроса.

| Запрос | Пример JSON или пустого тела |
| --- | --- |
| `GET /api/health` | `{"status":"ok","schema_version":3,"worker_running":true,"model":"qwen3-vl:2b","model_verified":false,"scheduler_enabled":false,"scheduler_running":false}` |
| `GET /api/overview` | `{"sources":0,"offers":0,"successful_runs":0,"last_updated_at":null,"recent_offers":[]}` |
| `GET /api/sources` | `[{"id":"s1","name":"Books","product_count":0,"last_status":null}]` |
| `POST /api/sources` с SourceInput | `{"id":"s1","name":"Books","mode":"extended","parser_type":"visual"}` |
| `GET /api/sources/s1` | `{"id":"s1","url":"https://books.toscrape.com/","is_active":true}` |
| `PATCH /api/sources/s1` с SourceInput, mode=basic | `{"id":"s1","mode":"basic"}` |
| `DELETE /api/sources/s1` | 204, пустое тело |
| `GET /api/runs?limit=1` | `[{"id":"r1","source_id":"s1","status":"completed","products_found":6}]` |
| `GET /api/runs/r1` | `{"id":"r1","status":"completed","errors":[]}` |
| `GET /api/products?limit=1` | `[{"id":"p1","name":"A Light in the Attic","article":null}]` |
| `GET /api/products/p1` | `{"id":"p1","name":"A Light in the Attic","offers":[{"id":"o1","price":"51.77"}]}` |
| `GET /api/products/p1/comparison?quantity=2` | `{"offers":[],"comparable_groups":[],"requested_quantity":"2","order_totals":[]}` для товара без сопоставимых предложений |
| `GET /api/products/p1/candidates` | `[]` при отсутствии кандидатов |
| `GET /api/offers?source_id=s1` | `[{"id":"o1","source_id":"s1","product_id":"p1","source_name":"Books","price":"51.77"}]` |
| `GET /api/offers/o1` | `{"id":"o1","price":"51.77","currency":"GBP","quantity":null}` |
| `PATCH /api/offers/o1/product` с `{"product_id":"p1"}` | `{"id":"o1","product_id":"p1"}` |
| `GET /api/offers/o1/analytics` | `{"current_price":"51.77","minimum":"51.77","maximum":"51.77","observation_count":1}` |
| `GET /api/offers/o1/forecast?horizon=14&method=all` | `{"offer_id":"o1","horizon":14,"forecast":[],"forecasts":[],"message":"Insufficient observations or history duration for this horizon"}` |
| `GET /api/offers/o1/recommendations` | `[{"code":"target_reached","message":"Достигнута целевая цена."}]` при выполнении условий |
| `GET /api/watchlist` | `[]` для пустого списка |
| `POST /api/watchlist` с WatchInput | `{"id":"w1","offer_id":"o1","is_running":0}` |
| `PUT /api/watchlist/w1` с WatchInput | `{"id":"w1","offer_id":"o1","monitoring_interval":3600}` |
| `DELETE /api/watchlist/w1` | 204, пустое тело |
| `POST /api/monitoring/check` | `{"submitted":["w1"],"skipped":[]}` |
| `GET /api/watchlist/w1/history` | `[{"watch_id":"w1","error":null,"runs":[{"id":"r1","status":"completed"}]}]` |
| `POST /api/searches` с SearchInput | `{"id":"q1","status":"completed","results":[],"runs":[],"submission_errors":{}}` без сканирования и совпадений |
| `GET /api/searches/q1` | `{"id":"q1","status":"completed","results":[{"offer_id":"o1"}]}` |

