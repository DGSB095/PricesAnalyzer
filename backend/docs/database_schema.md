# SQLite: схема серверного MVP

Схема серверной базы отделена от прежней CLI-базы. Версии и SQL миграций находятся
в `prices_analyzer/server/storage.py`, текущая версия — 3.

```mermaid
erDiagram
    sources ||--o{ offers : contains
    products ||--o{ offers : groups
    sources ||--o{ parsing_runs : collects
    offers ||--o{ offer_history : observes
    parsing_runs o|--o{ offer_history : produces
    parsing_runs ||--o{ parsing_errors : reports
    offers ||--o{ offer_keys : identifies
    products o|--o{ watchlist : watches
    offers o|--o{ watchlist : watches
    watchlist o|--o{ watch_checks : checks
    watch_checks ||--o{ watch_check_runs : links
    parsing_runs ||--o{ watch_check_runs : links
    schema_migrations {
        INTEGER version PK
    }
    legacy_imports {
        TEXT origin PK
    }
    product_searches {
        TEXT id PK
        TEXT run_ids
    }
```

`run_ids` задачи поиска — JSON-список, поэтому для него нет ребра внешнего ключа.

| Таблица | Назначение и существенные поля |
| --- | --- |
| `sources` | UUID, name, уникальный url, domain, parser_type, mode, is_active, даты создания/изменения/сбора |
| `products` | Логический товар: UUID, nullable name/description/article/manufacturer/category, даты |
| `offers` | Конкретное предложение: source_id, product_id, external_id, имя/артикул/описание/URL; последняя цена и её дата, остаток, статус, единица, минимальная партия |
| `offer_keys` | Уникальная пара `(source_id, identity_key)` → offer_id, несколько устойчивых ключей одного предложения |
| `offer_history` | UUID, offer_id, nullable parsing_run_id, цена/валюта/остаток/статус/единица/партия на момент наблюдения, raw_price, price_kind, UTC-время, JSON provenance |
| `parsing_runs` | source_id, статус, начало/конец, страницы, найденные/новые/обновлённые предложения, счётчик и последняя ошибка |
| `parsing_errors` | run_id, URL, stage, тип и текст ошибки, время |
| `watchlist` | Ровно одна цель: product_id или offer_id; target_price/currency, интервал, активность, last/next check, is_running, last_error |
| `watch_checks` | История проверок и их ошибок |
| `watch_check_runs` | Связь между проверкой и запусками источников |
| `product_searches` | Параметры поиска, связанные запуски и ошибки постановки |
| `schema_migrations` | Версия и время применения |
| `legacy_imports` | Путь импортированной старой базы и время, защита от повторного импорта |

Все связи включены через `PRAGMA foreign_keys=ON`. Есть индексы по source/product,
времени истории и запуска, обновлению предложений, ошибкам и времени очередной проверки.
Частичный уникальный индекс запрещает два `pending/running` запуска одного источника.
Для watchlist уникальны offer_id и product_id; две одинаковые цели создать нельзя.

## Данные и наблюдения

Цена и количества хранятся десятичными строками, а не SQLite REAL. Отсутствие — SQL NULL.
Нулевой остаток не следует из отсутствия поля или текста «нет в наличии» автоматически.
Минимальная партия — отдельная колонка. Даты — ISO 8601 UTC с микросекундами и `+00:00`.

Каждое новое по времени наблюдение добавляет строку; `(offer_id, observed_at)` уникально.
Повтор той же записи идемпотентен, разные значения в то же время отклоняются.
Новая неизвестная цена записывается как NULL в историю и не затирает `offers.price`.
`price_observed_at` показывает действительную свежесть цены; `last_seen_at` — обнаружение предложения.
Поздний импорт старого наблюдения не заменяет более свежие значения в offers.

`price_kind`: exact, missing, ambiguous, from, range. Для «от» и диапазонов raw_price
сохраняется, числовая точная цена остаётся NULL. Статические изменения и конфликты
catalog/detail находятся в provenance каждого наблюдения.

Сохранение предложения, логического товара, идентификаторов и наблюдения — одна транзакция.
Частичный запуск может сохранить успешные предложения и ошибки неуспешных. Отсутствие
товара в запуске не удаляет его и не меняет наличие. DELETE source в API означает отключение,
поэтому история и внешние ключи сохраняются. Удаление watchlist не удаляет предложение.

## Идентичность

Предпочтение: external_id, нормализованный product_url, артикул внутри источника,
затем хеш названия/описания/единицы. Цена и остаток не входят в ключ.
Если разные ключи указывают на разные существующие предложения, запись отклоняется для проверки.
Одинаковые названия и артикулы между источниками не приводят к автоматическому объединению.
Ручное связывание доступно через PATCH `/api/offers/{id}/product`.

## Миграция

`init-db` обнаруживает версию и последовательно применяет отсутствующие миграции в транзакции.
Перед обновлением непустой серверной базы создаётся SQLite backup; неподдерживаемая
версия отклоняется. Версия 1 создаёт таблицы, версия 2 добавляет индексы последних запусков/предложений.

`import-legacy` читает старые `products/suppliers/offers/observations` только на чтение,
предварительно создаёт backup и переносит все записи одной транзакцией. Сохраняет прежние
логические связи. `minimum_quantity` становится `minimum_order_quantity`, а quantity остаётся NULL.
Доставка, расходы, supplier и исходный product_id сохранены в provenance.record.
Исходная база не меняется. Файлы SQLite, backup и lock исключены из Git.

Миграция 3 добавляет производителя к предложению, старую цену, скидку и доставку к предложению
и наблюдению, журнал проверок мониторинга и задачи поиска. Текущие старая цена, скидка и доставка
относятся к ценовому снимку. Для имеющихся записей новые значения изначально NULL.
Счётчики запуска обновляются в транзакции сохранения наблюдения. Для одного запуска повторно
встреченное предложение учитывается один раз. После удаления цели watch_id в журнале становится NULL.
Прогноз рассчитывается по истории по запросу и в SQLite не записывается.


## Файл базы и справочник полей

SQLite подходит локальному приложению с одним worker: файл легко скопировать через SQLite Backup API, отдельный сервер БД не нужен. Путь по умолчанию в серверном пакете — `backend/db/analyzer.sqlite3`. Относительный `DATABASE_PATH` вычисляется от рабочего каталога. `--db` перед подкомандой имеет приоритет. Выполните `python -m prices_analyzer.server init-db` для новой или обновляемой базы, `python -m prices_analyzer.server backup db/analyzer.sqlite3` для резервной копии. При WAL используйте эту команду для согласованного снимка. Справочник содержит тип, NULL, DEFAULT, ограничения и назначение каждого поля и индекса. [Поля SQLite](DATABASE_FIELDS.md)

Один логический товар может иметь несколько предложений, каждое с собственной ценой и источником. Например, такой товар связывается с предложением A, у которого в истории есть значения 10.00 и 9.50 за два дня. Предложение B того же товара может иметь цену 11.00. Общая цена в products скрыла бы различие поставщиков. Отдельная связь между `watch_checks` и `parsing_runs` хранится в `watch_check_runs`. Составной ключ допускает много запусков на проверку и много связей на запуск.

## Проверенные запросы

Именованные параметры передавайте через словарь в `sqlite3.Connection.execute`.

```sql
SELECT * FROM sources ORDER BY name;
SELECT * FROM products ORDER BY name;
SELECT * FROM offers WHERE product_id = :product_id ORDER BY source_id;
SELECT observed_at, price, currency, quantity, availability_status
FROM offer_history WHERE offer_id = :offer_id ORDER BY observed_at;
SELECT price, currency, price_observed_at FROM offers WHERE id = :offer_id;
SELECT currency, price_unit,
       MIN(CAST(price AS NUMERIC)) AS minimum,
       MAX(CAST(price AS NUMERIC)) AS maximum
FROM offer_history
WHERE offer_id = :offer_id AND price_kind = 'exact' AND price IS NOT NULL
GROUP BY currency, price_unit;
SELECT w.id, w.next_check_at, COALESCE(p.name, o.name) AS name
FROM watchlist AS w
LEFT JOIN products AS p ON p.id = w.product_id
LEFT JOIN offers AS o ON o.id = w.offer_id
WHERE w.is_active = 1;
SELECT r.*, s.name AS source_name
FROM parsing_runs AS r JOIN sources AS s ON s.id = r.source_id
ORDER BY r.started_at DESC;
```

SQL MIN/MAX здесь предназначены для просмотра. CAST AS NUMERIC может использовать двоичное представление. Для точных вычислений с длинной дробной частью используйте серверную аналитику с Decimal. Автоматические индексы SQLite поддерживают PRIMARY KEY и UNIQUE. `history_time` повторяет порядок колонок уникального ключа истории.

