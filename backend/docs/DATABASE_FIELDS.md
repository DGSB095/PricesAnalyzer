# Поля схемы SQLite

Колонки сверены с PRAGMA table_info и foreign_key_list. «—» означает отсутствие SQL DEFAULT.
Для обычной SQLite-таблицы TEXT PRIMARY KEY без явного NOT NULL формально допускает NULL. Store передаёт идентификаторы для штатных записей.

## legacy_imports

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `origin` | TEXT | да | — | PK (1) | Путь legacy-базы |
| `imported_at` | TEXT | нет | — | — | Время импорта |

## offer_history

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `offer_id` | TEXT | нет | — | FK → offers.id, UNIQUE с observed_at | Предложение поставщика |
| `parsing_run_id` | TEXT | да | — | FK → parsing_runs.id | Связанный запуск |
| `price` | TEXT | да | — | — | Точная цена |
| `currency` | TEXT | да | — | — | Валюта цены |
| `quantity` | TEXT | да | — | — | Наблюдаемый остаток |
| `availability_status` | TEXT | да | — | — | Распознанный статус наличия |
| `price_unit` | TEXT | да | — | — | Единица цены |
| `minimum_order_quantity` | TEXT | да | — | — | Минимальная партия |
| `price_kind` | TEXT | нет | — | — | Класс распознанной цены |
| `raw_price` | TEXT | да | — | — | Текст цены с исходным форматом |
| `observed_at` | TEXT | нет | — | UNIQUE с offer_id | Время снимка |
| `provenance` | TEXT | нет | — | — | JSON происхождения и конфликтов |
| `old_price` | TEXT | да | — | — | Прежняя цена на странице |
| `discount_percent` | TEXT | да | — | — | Размер скидки в процентах |
| `delivery_cost` | TEXT | да | — | — | Стоимость доставки |

## offer_keys

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `source_id` | TEXT | нет | — | PK (1), FK → sources.id | Источник предложения или запуска |
| `identity_key` | TEXT | нет | — | PK (2) | Ключ идентичности в пределах источника |
| `offer_id` | TEXT | нет | — | FK → offers.id | Предложение поставщика |

## offers

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `product_id` | TEXT | да | — | FK → products.id | Логический товар |
| `source_id` | TEXT | нет | — | FK → sources.id | Источник предложения или запуска |
| `external_id` | TEXT | да | — | — | Идентификатор у поставщика |
| `name` | TEXT | да | — | — | Название |
| `article` | TEXT | да | — | — | Артикул |
| `description` | TEXT | да | — | — | Описание товара |
| `product_url` | TEXT | да | — | — | Подтверждённая ссылка на карточку |
| `image_url` | TEXT | да | — | — | Адрес изображения |
| `price` | TEXT | да | — | — | Точная цена |
| `currency` | TEXT | да | — | — | Валюта цены |
| `quantity` | TEXT | да | — | — | Наблюдаемый остаток |
| `availability_status` | TEXT | да | — | — | Распознанный статус наличия |
| `price_unit` | TEXT | да | — | — | Единица цены |
| `minimum_order_quantity` | TEXT | да | — | — | Минимальная партия |
| `price_observed_at` | TEXT | да | — | — | Время текущей известной цены |
| `created_at` | TEXT | нет | — | — | Время создания |
| `updated_at` | TEXT | нет | — | — | Время изменения |
| `last_seen_at` | TEXT | нет | — | — | Дата последнего наблюдения |
| `manufacturer` | TEXT | да | — | — | Производитель |
| `old_price` | TEXT | да | — | — | Прежняя цена на странице |
| `discount_percent` | TEXT | да | — | — | Размер скидки в процентах |
| `delivery_cost` | TEXT | да | — | — | Стоимость доставки |

## parsing_errors

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `parsing_run_id` | TEXT | нет | — | FK → parsing_runs.id | Связанный запуск |
| `page_url` | TEXT | да | — | — | Адрес страницы |
| `stage` | TEXT | нет | — | — | Этап сбора |
| `error_type` | TEXT | нет | — | — | Класс ошибки |
| `message` | TEXT | нет | — | — | Текст ошибки |
| `created_at` | TEXT | нет | — | — | Время создания |

## parsing_runs

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `source_id` | TEXT | нет | — | FK → sources.id | Источник предложения или запуска |
| `status` | TEXT | нет | — | CHECK множества статусов Run | Состояние задания |
| `started_at` | TEXT | нет | — | — | Начало |
| `finished_at` | TEXT | да | — | — | Завершение |
| `pages_processed` | INTEGER | нет | 0 | — | Количество открытых страниц |
| `products_found` | INTEGER | нет | 0 | — | Сохранённые уникальные предложения |
| `products_created` | INTEGER | нет | 0 | — | Созданные предложения |
| `products_updated` | INTEGER | нет | 0 | — | Обновлённые предложения |
| `errors_count` | INTEGER | нет | 0 | — | Количество ошибок |
| `error_message` | TEXT | да | — | — | Последняя ошибка |

## product_searches

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `query` | TEXT | нет | — | — | JSON запроса поиска |
| `run_ids` | TEXT | нет | — | — | JSON списка идентификаторов запусков |
| `submission_errors` | TEXT | нет | — | — | JSON ошибок постановки |
| `created_at` | TEXT | нет | — | — | Время создания |

## products

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `name` | TEXT | да | — | — | Название |
| `description` | TEXT | да | — | — | Описание товара |
| `article` | TEXT | да | — | — | Артикул |
| `manufacturer` | TEXT | да | — | — | Производитель |
| `category` | TEXT | да | — | — | Категория |
| `created_at` | TEXT | нет | — | — | Время создания |
| `updated_at` | TEXT | нет | — | — | Время изменения |

## schema_migrations

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `version` | INTEGER | нет | — | PK (1) | Версия схемы |
| `applied_at` | TEXT | нет | — | — | Время применения |

## sources

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `name` | TEXT | нет | — | — | Название |
| `url` | TEXT | нет | — | UNIQUE | Адрес каталога |
| `domain` | TEXT | нет | — | — | Домен источника |
| `parser_type` | TEXT | нет | 'visual' | — | Тип сборщика |
| `is_active` | INTEGER | нет | 1 | — | Флаг активности |
| `mode` | TEXT | нет | 'extended' | — | Режим basic или extended |
| `created_at` | TEXT | нет | — | — | Время создания |
| `updated_at` | TEXT | нет | — | — | Время изменения |
| `last_parsed_at` | TEXT | да | — | — | Дата последнего успешного или частичного сбора |

## watch_check_runs

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `check_id` | TEXT | нет | — | PK (1), FK → watch_checks.id | Проверка мониторинга |
| `run_id` | TEXT | нет | — | PK (2), FK → parsing_runs.id | Запуск источника |

## watch_checks

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `watch_id` | TEXT | да | — | FK → watchlist.id ON DELETE SET NULL | Цель мониторинга |
| `started_at` | TEXT | нет | — | — | Начало |
| `finished_at` | TEXT | да | — | — | Завершение |
| `error` | TEXT | да | — | — | Ошибки проверки |

## watchlist

| Поле | Тип | NULL | DEFAULT | Ограничения | Назначение |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | да | — | PK (1) | Идентификатор записи |
| `product_id` | TEXT | да | — | FK → products.id, Частичный UNIQUE, XOR с offer_id | Логический товар |
| `offer_id` | TEXT | да | — | FK → offers.id, Частичный UNIQUE, XOR с product_id | Предложение поставщика |
| `target_price` | TEXT | да | — | — | Целевой порог |
| `target_currency` | TEXT | да | — | — | Валюта порога |
| `monitoring_interval` | INTEGER | нет | — | CHECK ≥ 60 | Интервал в секундах |
| `is_active` | INTEGER | нет | 1 | — | Флаг активности |
| `created_at` | TEXT | нет | — | — | Время создания |
| `last_checked_at` | TEXT | да | — | — | Последняя проверка |
| `next_check_at` | TEXT | нет | — | — | Следующая проверка |
| `is_running` | INTEGER | нет | 0 | — | Захват задачи |
| `last_error` | TEXT | да | — | — | Последняя ошибка мониторинга |

## Именованные индексы

| Индекс | Колонки | Назначение |
| --- | --- | --- |
| `check_history` | `watch_checks(watch_id, started_at)` | Журнал цели по дате |
| `errors_run` | `parsing_errors(parsing_run_id)` | Ошибки запуска |
| `history_run` | `offer_history(offer_id, parsing_run_id)` | Проверка наблюдения конкретного запуска |
| `history_time` | `offer_history(offer_id, observed_at)` | Хронологическая история |
| `offers_latest` | `offers(last_seen_at)` | Недавние предложения |
| `offers_product` | `offers(product_id)` | Предложения логического товара |
| `offers_source` | `offers(source_id)` | Выборка по источнику |
| `one_active_run` | `parsing_runs(source_id)` | Один pending/running запуск источника |
| `runs_source_started` | `parsing_runs(source_id, started_at)` | Последний запуск источника |
| `watch_due` | `watchlist(is_active, next_check_at)` | Выбор активных целей по времени следующей проверки |
| `watch_offer` | `watchlist(offer_id)` | Одна цель на предложение |
| `watch_product` | `watchlist(product_id)` | Одна цель на логический товар |
