# KTR-04: Campaign Creator

## Цель

Реализовать полную логику создания рекламной кампании в Adrobot:

- локальное создание кампании, Geo Stream, Offer Stream и связи с Offer;
- публикацию всего стартового набора в Keitaro;
- опциональную автоматическую публикацию после создания;
- обработку ошибок, частичного успеха и неопределённых результатов;
- API, хранение в PostgreSQL, миграции и автоматические тесты.

KTR-05 отвечает только за редактирование и синхронизацию уже созданной структуры.

## Что нужно сделать

### 1. Анализ требований и проектирование

- Изучить исходное задание, `clarifications.md`, `architecture.md` и результаты KTR-01.
- Изучить структуру кампаний, потоков и Offers Keitaro.
- Определить состав локального стартового набора:
  - кампания;
  - Geo Stream;
  - Offer Stream;
  - один Offer в составе Offer Stream.
- Определить состояния публикации кампании и синхронизации потоков/офферов.
- Определить правила частичного успеха, повторной публикации и reconcile.
- Не переносить в локальную модель лишние поля Keitaro.

### 2. Модель данных и миграции

#### 2.1. Таблица campaigns

| Поле | Тип PostgreSQL | Назначение |
|---|---|---|
| `id` | UUID | Локальный ID кампании |
| `keitaro_campaign_id` | BIGINT, NULL | ID кампании в Keitaro |
| `name` | VARCHAR(255) | Название кампании |
| `alias` | VARCHAR(255), UNIQUE | Alias для Keitaro и reconcile |
| `domain_id` | BIGINT | ID домена Keitaro |
| `group_id` | BIGINT | ID группы Keitaro |
| `traffic_source_id` | BIGINT | ID источника трафика Keitaro |
| `state` | VARCHAR(32) | Локальное состояние |
| `publish_status` | VARCHAR(32) | Статус публикации стартового набора |
| `published_at` | TIMESTAMPTZ, NULL | Дата успешной публикации |
| `created_at`, `updated_at` | TIMESTAMPTZ | Даты создания и изменения |

`geo_code` и `keitaro_offer_id` в `campaigns` не хранятся. Они сохраняются в потоках:
`geo_code` — в Geo Stream, `keitaro_offer_id` — в `streams_offers`.

#### 2.2. Таблица streams

| Поле | Тип PostgreSQL | Назначение |
|---|---|---|
| `id` | UUID | Локальный ID потока |
| `campaign_id` | UUID | FK на `campaigns.id` |
| `keitaro_stream_id` | BIGINT, NULL | ID потока в Keitaro |
| `name` | VARCHAR(255) | Название потока |
| `kind` | VARCHAR(16) | Локальный тип: `geo` или `offer` |
| `keitaro_type` | VARCHAR(16) | Тип Keitaro: `regular`, `forced`, `default` |
| `schema` | VARCHAR(16) | `landings`, `redirect`, `action` |
| `action_type` | VARCHAR(64) | Тип действия Keitaro |
| `action_payload` | JSONB, NULL | URL или данные действия |
| `geo_code` | VARCHAR(2), NULL | GEO для Geo Stream |
| `filters` | JSONB, NULL | Фильтры потока |
| `sync_status` | VARCHAR(32) | Состояние синхронизации |
| `created_at`, `updated_at` | TIMESTAMPTZ | Даты создания и изменения |

Ограничения:

- `kind IN ('geo', 'offer')`;
- `keitaro_type IN ('regular', 'forced', 'default')`;
- `schema IN ('landings', 'redirect', 'action')`;
- для `kind = 'geo'` обязателен `geo_code`; для `kind = 'offer'` он должен быть `NULL`;
- уникальность `(campaign_id, geo_code)`;
- уникальность `(campaign_id, keitaro_stream_id)`;
- допустимые значения `sync_status`.

#### 2.3. Таблица streams_offers

| Поле | Тип PostgreSQL | Назначение |
|---|---|---|
| `id` | UUID | Локальный ID связи |
| `stream_id` | UUID | FK на `streams.id` |
| `keitaro_offer_id` | BIGINT | ID оффера в Keitaro |
| `keitaro_offer_stream_id` | BIGINT, NULL | ID связи Offer с потоком в Keitaro |
| `name` | VARCHAR(255), NULL | Название оффера, если известно |
| `weight` | NUMERIC(10,4) | Вес оффера |
| `is_weight_locked` | BOOLEAN | Признак фиксации веса |
| `is_archived` | BOOLEAN | Признак архивного состояния |
| `sync_status` | VARCHAR(32) | Состояние синхронизации |
| `created_at`, `updated_at` | TIMESTAMPTZ | Даты создания и изменения |

Ограничения:

- `keitaro_offer_id > 0`;
- `weight BETWEEN 0 AND 100`;
- уникальность `(stream_id, keitaro_offer_id)`;
- уникальность `keitaro_offer_stream_id` (NULL допускается);
- допустимые значения `sync_status`.

#### 2.4. Состояния

`campaigns.publish_status` описывает публикацию всего стартового набора:

- `draft` — локальный набор создан, публикации не было;
- `publishing` — публикация выполняется;
- `published` — кампания и оба потока успешно созданы в Keitaro;
- `publication_failed` — одна из операций подтверждённо завершилась ошибкой;
- `publication_unknown` — результат хотя бы одной операции неизвестен.

`published` устанавливается только после успешной публикации кампании, Geo Stream
и Offer Stream вместе с Offer.

`streams.sync_status` и `streams_offers.sync_status`:

- `pending_create` — создан локально, не отправлен;
- `synced` — синхронизирован с Keitaro;
- `pending_update`, `pending_delete`, `removed` — используются в KTR-05;
- `failed` — подтверждённая ошибка;
- `unknown` — результат неизвестен.

#### 2.5. ORM и Alembic

- Создать модели `Campaign`, `Stream`, `StreamOffer`.
- Настроить связи `Campaign → Stream → StreamOffer`.
- Создать Alembic-миграцию.
- Обновить `alembic/env.py` для использования `Base.metadata`.
- Не изменять уже применённые миграции.

### 3. Локальное создание кампании

`POST /campaigns` принимает:

- `name` — непустое название;
- `geo_code` — GEO-код из двух латинских букв;
- `keitaro_offer_id` — положительный ID оффера Keitaro;
- `domain_id`, `group_id`, `traffic_source_id` — положительные ID Keitaro.

В одной транзакции создаются:

1. Кампания в `campaigns`.
2. Geo Stream:
   - `kind = geo`;
   - `name = Geo`;
   - `schema = redirect`;
   - `action_type = http`;
   - `action_payload = https://google.com`;
   - фильтр `country` с режимом `accept` и `geo_code`;
   - `sync_status = pending_create`.
3. Offer Stream:
   - `kind = offer`;
   - `name = Offers`;
   - `schema = landings`;
   - `action_type = http`;
   - `sync_status = pending_create`.
4. Запись Offer в `streams_offers`:
   - `keitaro_offer_id`;
   - `weight = 100`;
   - `is_weight_locked = false`;
   - `is_archived = false`;
   - `sync_status = pending_create`.

Кампания создаётся в `state = active`, `publish_status = draft`.

При `CAMPAIGN_AUTO_PUBLISH=false` создание не обращается к Keitaro.

### 4. Публикация стартового набора

`POST /campaigns/{id}/publish`:

1. Атомарно переводит кампанию в `publishing`.
2. Создаёт кампанию в Keitaro, если `keitaro_campaign_id` отсутствует.
3. Сохраняет `keitaro_campaign_id`.
4. Создаёт Geo Stream через `POST /streams`, сохраняет `keitaro_stream_id`.
5. Создаёт Offer Stream через `POST /streams` с Offer, сохраняет
   `keitaro_stream_id` и `keitaro_offer_stream_id`.
6. Устанавливает `sync_status = synced` для успешных потоков и Offers.
7. Вычисляет общий `publish_status`.

Правила:

- `published` и `publishing` не допускают повторный Publish.
- `draft` и `publication_failed` допускают публикацию.
- `publication_unknown` сначала проходит reconcile; повторное создание
  выполняется только после подтверждённой проверки.
- При частичном успехе:
  - успешные объекты сохраняются;
  - неуспешные получают `failed` или `unknown`;
  - общий статус `publication_failed` или `publication_unknown`;
  - повторный Publish создаёт только недостающие объекты.
- При ошибке сохранения результата после успешного создания в Keitaro
  локальные данные сохраняются, а восстановление выполняется через reconcile.
- Параллельные Publish защищены состоянием `publishing` и блокировкой строки.
- Автоматических повторных запросов нет.

### 5. Проверка результата публикации

`POST /campaigns/{id}/reconcile`:

- для `published` возвращает текущее состояние;
- для `draft` возвращает `409`;
- для `publishing`, `publication_failed` и `publication_unknown` проверяет
  фактическое состояние в Keitaro;
- ищет кампанию по alias с постраничным `GET /campaigns`;
- получает потоки через `GET /campaigns/{id}/streams`;
- сопоставляет Geo Stream по `schema`, `action_type`, `action_payload` и
  фильтру страны;
- сопоставляет Offer Stream по `schema`, `action_type` и Offer;
- при нескольких совпадениях возвращает `409` и не выбирает объект
  автоматически;
- при успешной проверке обновляет `keitaro_*` идентификаторы и статусы;
- не удаляет и не перезаписывает локальные данные при ошибке Keitaro.

### 6. Автоматическая публикация

Добавить настройку:

```env
CAMPAIGN_AUTO_PUBLISH=false
```

- `false` — публикация только по кнопке Publish.
- `true` — после успешного локального создания сразу выполняется полная
  публикация набора.
- При `true` и отсутствии настроенного Keitaro приложение не должно
  запускаться.
- Автопубликация выполняется синхронно, без фоновых очередей.
- Если автопубликация завершилась ошибкой, локальная кампания сохраняется,
  `publish_status` не равен `published`, поэтому Frontend показывает кнопку
  Publish для повтора.

### 7. API

| Метод | Endpoint | Назначение |
|---|---|---|
| `POST` | `/campaigns` | Создать локальный стартовый набор |
| `GET` | `/campaigns/{id}` | Получить кампанию с потоками и Offers |
| `POST` | `/campaigns/{id}/publish` | Опубликовать набор в Keitaro |
| `POST` | `/campaigns/{id}/reconcile` | Проверить результат публикации |
| `GET` | `/offers` | Список/поиск Offers Keitaro для выбора `offer_id` |
| `GET` | `/offers/{id}` | Получить Offer Keitaro по ID |

Ответы `POST /campaigns`, `GET /campaigns/{id}`, publish и reconcile содержат:

- данные кампании;
- список потоков;
- Offers внутри Offer Stream;
- `publish_status` кампании и `sync_status` потоков/офферов.

Коды ошибок:

- `404` — кампания не найдена;
- `409` — недопустимое состояние, конфликт или неоднозначная проверка;
- `502` — подтверждённая ошибка или некорректный ответ Keitaro;
- `504` — таймаут Keitaro;
- `500` — ошибка локального сохранения;
- `503` — Keitaro не настроен;
- `422` — ошибка валидации.

### 8. Сервисный слой

- `CampaignCreatorService` — создание локального набора и опциональная
  автопубликация.
- `CampaignService` — локальное создание и чтение кампании с потоками.
- `CampaignPublishingService` — публикация, частичный успех, reconcile,
  состояния и защита от параллельных запросов.
- `OfferService` — read-only получение Offers Keitaro.

Бизнес-логика не должна находиться в API-маршрутах.

### 9. Тестирование

Проверить:

- локальное создание кампании, Geo Stream, Offer Stream и Offer;
- отсутствие запросов к Keitaro при `CAMPAIGN_AUTO_PUBLISH=false`;
- валидацию входных данных;
- успешную публикацию всего набора;
- сохранение всех `keitaro_*` идентификаторов;
- частичный успех и повторную отправку только недостающих объектов;
- ошибки кампании и потоков;
- таймауты, сетевые ошибки и некорректные ответы;
- reconcile кампании и потоков;
- отсутствие дубликатов при повторной публикации;
- защиту от параллельных Publish;
- `CAMPAIGN_AUTO_PUBLISH=true` при успехе и ошибке;
- миграции на чистой БД.

Тесты Keitaro выполняются через mock HTTP, без реального Keitaro.

### 10. Документация

- Обновить `README.md`.
- Обновить `docs/architecture.md`.
- Зафиксировать настройку `CAMPAIGN_AUTO_PUBLISH` в `.env.example` и Compose.

## Критерии готовности

- [ ] Созданы таблицы `campaigns`, `streams`, `streams_offers`.
- [ ] Созданы модели и Alembic-миграции.
- [ ] `POST /campaigns` создаёт кампанию, Geo Stream, Offer Stream и Offer
  в одной транзакции.
- [ ] Создание не обращается к Keitaro при `CAMPAIGN_AUTO_PUBLISH=false`.
- [ ] `geo_code` хранится в Geo Stream, `keitaro_offer_id` — в `streams_offers`.
- [ ] Publish создаёт кампанию и оба потока в Keitaro.
- [ ] Сохраняются `keitaro_campaign_id`, `keitaro_stream_id`,
  `keitaro_offer_stream_id`.
- [ ] `published` устанавливается только при успешной публикации всего набора.
- [ ] Реализован частичный успех и повторная отправка только недостающих
  объектов.
- [ ] Реализована обработка неопределённых результатов и reconcile.
- [ ] Повторный Publish не создаёт дубликаты.
- [ ] Реализована защита от параллельных Publish.
- [ ] Реализована настройка `CAMPAIGN_AUTO_PUBLISH` (по умолчанию `false`).
- [ ] API возвращает кампанию с потоками и Offers.
- [ ] Реализованы автоматические тесты.
- [ ] Обновлена документация.

## Где в продукте

Backend Adrobot:

- создание локальной кампании и стартовых потоков;
- публикация стартового набора в Keitaro;
- проверка результата публикации;
- выбор Offers Keitaro.

## Чего НЕ делаем

- Не реализуем Frontend.
- Не реализуем редактирование потоков после создания — это KTR-05.
- Не реализуем `FEATCH STREAMS FROM KT`, `Push to KT` и `Cancel` — это KTR-05.
- Не реализуем добавление, удаление и восстановление офферов в редакторе.
- Не реализуем управление весами и `Pin` — это KTR-05.
- Не реализуем синхронизацию изменений после публикации.
- Не реализуем удаление и восстановление кампаний.
- Не реализуем авторизацию пользователей.
- Не дублируем HTTP-клиент Keitaro из KTR-03.

## Контекст

Adrobot — самостоятельное приложение с Frontend, Backend и PostgreSQL.
Keitaro — внешняя система. Пользователь создаёт кампанию в Adrobot; локально
сохраняется полный стартовый набор. Публикация в Keitaro выполняется отдельно:
по кнопке Publish или автоматически при `CAMPAIGN_AUTO_PUBLISH=true`.

Начальные потоки:

- Geo Stream перенаправляет пользователей выбранной страны на Google;
- Offer Stream перенаправляет на выбранный Offer Keitaro.

После публикации редактирование потоков и Offers выполняется в KTR-05.

## Зависимости

- KTR-01 — Research Keitaro.
- KTR-02 — Project Setup.
- KTR-03 — Keitaro Client.
- `docs/architecture.md`.
- `docs/requirements/original-task.md`.
- `docs/requirements/clarifications.md`.
- `docs/keitaro-api-analysis.md`.

## Результат

Работающий Backend-модуль Campaign Creator:

- локальная кампания с двумя потоками и Offer;
- публикация полного стартового набора в Keitaro;
- автоматическая публикация по настройке;
- обработка частичных и неопределённых результатов;
- API, миграции, тесты и документация.
