# Анализ Keitaro Admin API для Adrobot

**Задача:** KTR-01 — исследование Keitaro API.
**Дата исследования:** 2026-11-20.
**Статус:** исследовательский документ; исходное исследование — 2026-11-20, live-проверки и E2E — 2026-11-24 (разделы 6.4 и 16).

## Источники

1. `docs/keitaro-api.yaml` — предоставленная OpenAPI-спецификация Keitaro Admin API (OpenAPI 3.0.0, сервер `/admin_api/v1`, 87 путей, 119 операций, 69 схем).
2. Официальная документация Keitaro Admin API: <https://docs.keitaro.io/en/development/admin-api.html>.
3. Официальная документация Keitaro по фильтрам: <https://docs.keitaro.io/en/campaigns-and-streams/filtering.html>.
4. Официальная документация Keitaro по PHP-интерфейсам потоков: <https://docs.keitaro.io/en/development/php-interfaces.html>.
5. Официальная документация Keitaro по потокам (Flows): <https://docs.keitaro.io/en/campaigns-and-streams/streams.html>.
6. Официальная документация Keitaro MCP (используется только как источник сведений о поведении обновления потоков): <https://docs.keitaro.io/en/settings/mcp.html>.
7. Официальная OpenAPI-спецификация Keitaro, доступная онлайн: <https://admin-api.docs.keitaro.io/openapi.json> (сверена с предоставленной спецификацией по ключевым схемам кампаний, потоков и офферов).

## Легенда статусов

- **Подтверждено спецификацией** — операция, поле или структура присутствуют в `docs/keitaro-api.yaml`.
- **Подтверждено официальной документацией** — сведение подтверждено официальным источником Keitaro.
- **Требует проверки** — возможность или значение не зафиксированы документацией; необходимо получить ответ целевого экземпляра Keitaro (например, `GET /stream_filters` или `GET /streams_actions`).
- **Не подтверждено** — документация не содержит сведений; использовать нельзя без отдельной проверки.
- **Подтверждено live-проверкой** — проверено GET-запросами 2026-11-20 и/или изменяющими запросами в live smoke/E2E 2026-11-24; результаты приведены в разделах 6.4 и 16.

На 2026-11-20 после согласования с владельцем выполнены только GET-запросы к тестовому Keitaro: справочники `stream_types`, `stream_schemas`, `stream_filters`, `streams_actions` и данные тестовой кампании и её потоков. Изменяющих запросов тогда не выполнялось. 2026-11-24 в рамках отдельного smoke/E2E выполнены изменяющие запросы к тестовому стенду (раздел 16). При расхождении фактического ответа со схемой предоставленной спецификации приоритет имеет фактический ответ; расхождения зафиксированы ниже.

**Обновление 2026-11-21 (KTR-05):** настроенный ключ Keitaro вернул HTTP 401 `Invalid API key` при попытке GET `/campaigns`. Изменяющие live-запросы для проверки `PUT /streams/{id}` не выполнялись; семантика удаления Offer через исключение из массива `offers` остаётся неподтверждённой. **Актуализировано 2026-11-24:** подтверждена, см. раздел 16.

**Обновление 2026-11-22:** `https://tlgk.host/admin/` возвращает HTTP 403; причина недоступности не установлена. Live-проверка Keitaro невозможна, разработка и проверка выполняются на mock-ответах. **Актуализировано 2026-11-24:** доступ к тестовому стенду восстановлен, live E2E выполнен, см. раздел 16.

**Обновление 2026-11-24 (live smoke и E2E):** доступ к тестовому Keitaro восстановлен на новом стенде. Read-only проверки подтвердили каталоги и модели; клиентский smoke и полный E2E через Backend + PostgreSQL прошли. Подтверждена семантика `PUT /streams/{id}`: массив `offers` заменяет состав целиком, удаление Offer исключением из массива работает, ответ содержит полный состав. Обнаружено и исправлено расхождение: `filters[].oid` стенд возвращает числом, спецификация описывает строкой; `KeitaroFilter` нормализует значение к строке. Подробности — раздел 16.

---

## 1. Обзор возможностей Keitaro Admin API

Keitaro Admin API — HTTP JSON API для управления ресурсами трекера. Базовая точка входа в предоставленной спецификации задана относительно: `servers: - url: /admin_api/v1`. Полный адрес имеет вид `https://<адрес-трекера>/admin_api/v1`.

API покрывает, в частности, следующие группы ресурсов:

| Группа | Назначение | Отношение к Adrobot |
|---|---|---|
| Campaigns | Кампании | Непосредственно используется: Publish, получение состояния |
| Flows (Streams) | Потоки кампании | Непосредственно используется: Fetch, Push, управление потоками |
| Offers | Офферы | Используется: глобальный список, получение Offer по ID |
| Domains | Домены | Используется для выбора домена при создании кампании |
| Groups | Группы кампаний/офферов/доменов | Используется для выбора группы кампании |
| Traffic sources | Источники трафика | Используется для выбора источника кампании |
| Affiliate networks | Партнёрские сети | Для сценариев Adrobot не требуется: офферы уже существуют в Keitaro |
| Landing pages | Лендинги | Вне рамок Adrobot |
| Reports, clicks, conversions | Отчёты и статистика | Вне рамок Adrobot |
| Users, botlist, logs | Административные ресурсы | Вне рамок Adrobot |

Ключевой вывод: для сценариев Adrobot API предоставляет необходимый набор операций над кампаниями, потоками, офферами и справочниками. Однако структура потоков описывается динамически: конкретные имена фильтров и типы действий не перечислены в спецификации, а возвращаются отдельными справочными endpoints. Это создаёт зависимость от целевого экземпляра Keitaro и должно быть учтено при проектировании `KeitaroClient`.

---

## 2. Авторизация и общие правила взаимодействия

### 2.1. Авторизация

**Подтверждено спецификацией:** используется схема `ApiKeyAuth`:

```yaml
securitySchemes:
  ApiKeyAuth:
    type: apiKey
    in: header
    name: Api-Key
```

Все операции в спецификации защищены `ApiKeyAuth`. Ключ передаётся в HTTP-заголовке `Api-Key`.

**Подтверждено официальной документацией:** помимо заголовка `Api-Key`, Admin API поддерживает `Authorization: Bearer <ключ>`. В предоставленной спецификации Bearer не описан. Для Adrobot достаточно `Api-Key`, если не будет отдельного требования использовать Bearer.

Ключ должен храниться только на Backend Adrobot и не передаваться во Frontend, не попадать в логи и ответы API.

### 2.2. Базовый URL

**Подтверждено спецификацией:** сервер задан относительным путём `/admin_api/v1`. Адрес трекера должен задаваться конфигурацией (переменная окружения), а не быть захардкоженным.

### 2.3. HTTP-методы и семантика

**Подтверждено спецификацией:** используются методы `GET`, `POST`, `PUT`, `DELETE`.

**Подтверждено официальной документацией Keitaro:**

- `GET` — получение информации.
- `POST` — создание объектов и выполнение действий.
- `PUT` — обновление существующих данных.
- `DELETE` — удаление/архивация данных.

Официальная документация явно указывает: «The PUT method updates only the fields provided in the request body» и «Parameters that are not included in the request remain unchanged». При этом отдельно требуется проверить поведение массивов (`offers`, `filters`, `landings`) при `PUT /streams/{id}` — см. раздел 14.

### 2.4. Формат данных

**Подтверждено спецификацией:**

- Тела запросов и ответов — `application/json`.
- Идентификаторы объектов — целые числа (`integer`). В Adrobot для внешних идентификаторов следует использовать `BIGINT`.
- Даты (`created_at`, `updated_at`) представлены строками; формат в спецификации не зафиксирован.

### 2.5. Пагинация и фильтрация списков

**Подтверждено спецификацией:**

| Endpoint | Параметры | Примечание |
|---|---|---|
| `GET /campaigns` | `offset`, `limit` (integer, необязательные) | Единственный список с документированной пагинацией |
| `GET /offers` | Нет параметров | Весь список одним ответом |
| `GET /domains` | Нет параметров | Весь список |
| `GET /traffic_sources` | Нет параметров | Весь список |
| `GET /groups` | `type` (обязательный) | `campaigns`, `offers`, `landings`, `domains` |
| `GET /campaigns/{id}/streams` | Только path-параметр `id` | Список потоков кампании; полнота не описана |
| `GET /streams/search` | `query` (обязательный) | Семантика поиска не описана |

Ограничение: у `GET /offers` нет серверного поиска, фильтров и пагинации. Для выбора Offer по номеру Adrobot должен получать весь список и фильтровать его на своей стороне либо использовать `GET /offers/{id}` после получения номера от пользователя. При большом количестве офферов это влияет на производительность.

Параметры сортировки в спецификации отсутствуют для перечисленных списков; порядок элементов задаётся Keitaro.

### 2.6. Пакетные операции

**Подтверждено официальной документацией:** Keitaro упоминает объединение нескольких запросов через `?batch` (или `?bulk`). В предоставленной OpenAPI-спецификации эти возможности не описаны, их семантика, ограничения и поведение при частичной ошибке не зафиксированы.

**Вывод:** не полагаться на `?batch`/`?bulk` при проектировании Push, пока поведение не подтверждено отдельно. Базовый сценарий — последовательные одиночные запросы.

### 2.7. Идемпотентность, транзакции и повторные запросы

**Не подтверждено:** в спецификации и официальной документации отсутствуют:

- ключи идемпотентности;
- гарантии атомарности нескольких операций;
- описание автоматических повторов;
- правила безопасного повторного выполнения `POST`/`PUT`/`DELETE` после сетевой ошибки;
- ограничения частоты запросов (rate limits);
- документированные таймауты.

**Вывод:** клиент не должен автоматически повторять изменяющие запросы. Решение о повторе принимает бизнес-сервис после проверки фактического состояния объекта через `GET`.

---

## 3. API для работы с кампаниями

### 3.1. Операции

**Подтверждено спецификацией:**

| Метод | Путь | Назначение | Параметры | Тело запроса | Успешный ответ |
|---|---|---|---|---|---|
| GET | `/campaigns` | Список кампаний | `offset`, `limit` | — | `Campaign[]` |
| POST | `/campaigns` | Создание кампании | — | `CampaignRequest` + обязательные `alias`, `name` | `Campaign` |
| GET | `/campaigns/{id}` | Получение кампании | `id` | — | `Campaign` |
| PUT | `/campaigns/{id}` | Обновление кампании | `id` | `CampaignRequest` | `Campaign` |
| DELETE | `/campaigns/{id}` | Перемещение в архив | `id` | — | `201`, схема `Domain` (см. замечания) |
| POST | `/campaigns/{id}/clone` | Клонирование | `id` | — | `Campaign` |
| POST | `/campaigns/{id}/disable` | Отключение | `id` | — | `Campaign` |
| POST | `/campaigns/{id}/enable` | Включение | `id` | — | `Campaign` |
| POST | `/campaigns/{id}/restore` | Восстановление из архива | `id` | — | `Campaign` |
| GET | `/campaigns/deleted` | Список архивных кампаний | — | — | `Campaign[]` |
| POST | `/campaigns/clean_archive` | Очистка архива | — | — | Без схемы |

### 3.2. Схема `Campaign` (ответ)

**Подтверждено спецификацией.** Основные поля:

| Поле | Тип | Примечание |
|---|---|---|
| `id` | integer | ID кампании в Keitaro |
| `alias` | string | Alias кампании; в описании указано, что пустое значение генерируется автоматически |
| `name` | string | Название |
| `type` | string | `position` / `weight`; по умолчанию `position` |
| `state` | string | `active` / `disabled` / `deleted`; по умолчанию `active` |
| `group_id` | integer | ID группы |
| `traffic_source_id` | integer | ID источника трафика |
| `cookies_ttl` | integer | По умолчанию 24 |
| `cost_type` | string | `CPM`, `CPC`, `CPUC`, `RevShare`, `CPA`, `CPS`, `CPUV`, `CPV` |
| `cost_value` | number | Стоимость |
| `cost_currency` | string | Валюта |
| `bind_visitors` | string | `s` / `sl` / `slo` |
| `parameters` | object | Параметры источника (`SourceParameters`) |
| `postbacks` | array | S2S postback-и |
| `notes` | string | Заметки |
| `created_at`, `updated_at` | string | Даты |

**Важно:** в схеме ответа `Campaign` предоставленной спецификации отсутствует поле `domain_id`, хотя в запросе `CampaignRequest` оно присутствует. **Live-проверка** показала, что фактический ответ `GET /campaigns/{id}` содержит `domain_id` и `domain`, а также ряд полей, отсутствующих в схеме (`bypass_cache`, `group`, `traffic_loss`, `uniqueness_method`, `uniqueness_param`, `uniqueness_use_cookies`, `notes`, `position` и др.). Схема спецификации неполная.

### 3.3. Схема `CampaignRequest` (запрос)

**Подтверждено спецификацией.** Основные поля:

| Поле | Тип | Обязательное | Примечание |
|---|---|---|---|
| `alias` | string | Да (`CampaignCreateRequired`) | Alias для URL; в описании `Campaign` указано, что пустое значение генерируется автоматически — противоречие |
| `name` | string | Да | Название кампании |
| `type` | string | Нет | `position` / `weight` |
| `cookies_ttl` | integer | Нет | По умолчанию 24 |
| `state` | string | Нет | `active` / `disabled` / `deleted` |
| `cost_type` | string | Нет | В запросе enum: `CPC`, `CPUC`, `CPM`; в ответе enum шире — несогласованность |
| `cost_value` | number | Нет | Стоимость |
| `cost_currency` | string | Нет | Валюта |
| `cost_auto` | boolean | Нет | Автоматические costs |
| `group_id` | string | Нет | В запросе тип `string`, в ответе `integer` — несогласованность |
| `bind_visitors` | string | Нет | `s` / `sl` / `slo` |
| `traffic_source_id` | integer | Нет | ID источника трафика |
| `parameters` | object | Нет | Параметры источника |
| `token` | string | Нет | Токен Click API |
| `domain_id` | integer | Нет | ID домена |
| `postbacks` | array | Нет | S2S postback-и |
| `notes` | string | Нет | Заметки |

**Подтверждено официальной документацией:** для создания кампании достаточно `alias` и `name`; остальные настройки Keitaro устанавливает по умолчанию.

### 3.4. Замечания и ограничения

1. **`GET /campaigns/{id}`** в спецификации описан только успешным ответом `200`; ошибки `404` и другие не перечислены. Фактическое поведение при отсутствии кампании требует проверки.
2. **`DELETE /campaigns/{id}`** возвращает `201` и схему `Domain`, что выглядит ошибкой спецификации. Семантика операции — архивация кампании.
3. **`alias`**: одновременно обязателен в `CampaignCreateRequired` и описан как допускающий пустое значение с автогенерацией. Уникальность alias в документации не зафиксирована.
4. **`domain_id`** отсутствует в схеме ответа `Campaign`, но фактический ответ содержит `domain_id` и `domain` (подтверждено live-проверкой). Проверка домена после публикации возможна.
5. **`group_id`** имеет разные типы в запросе (`string`) и ответе (`integer`).
6. **`cost_type`** имеет разные наборы значений в запросе и ответе.
7. **Пагинация**: `offset`/`limit` без описанных значений по умолчанию и без общего количества записей. Чтобы получить все кампании, нужно итерировать, пока ответ не станет короче `limit`.

### 3.5. Значение для Adrobot

Операции достаточны для первоначальной публикации кампании (`POST /campaigns`) и получения её состояния (`GET /campaigns/{id}`). Для сценария восстановления после неопределённого результата можно использовать `GET /campaigns` с пагинацией и сопоставление по `alias`/`name`; сохранение переданного alias подтверждено live E2E 2026-11-24, но поведение при коллизии alias не проверено.

---

## 4. API для работы с потоками

### 4.1. Операции

**Подтверждено спецификацией:**

| Метод | Путь | Назначение | Параметры | Тело запроса | Успешный ответ |
|---|---|---|---|---|---|
| GET | `/campaigns/{id}/streams` | Список потоков кампании | `id` кампании | — | `Stream[]` |
| POST | `/streams` | Создание потока | — | `StreamRequest` | `Stream` |
| GET | `/streams/{id}` | Получение потока | `id` потока | — | `Stream` |
| PUT | `/streams/{id}` | Обновление потока | `id` потока | `StreamRequestPut` | `Stream` |
| DELETE | `/streams/{id}` | Архивация потока | `id` потока | — | `Stream` |
| POST | `/streams/{id}/enable` | Включение | `id` потока | — | `Stream` |
| POST | `/streams/{id}/disable` | Отключение | `id` потока | — | `Stream` |
| POST | `/streams/{id}/restore` | Восстановление из архива | `id` потока | — | `Stream` |
| GET | `/streams/deleted` | Список архивных потоков | — | — | `Stream[]` |
| POST | `/streams/clean_archive` | Очистка архива | — | — | Без схемы |
| GET | `/streams/search` | Поиск потоков | `query` (обязательный) | — | `Stream[]` |

Отдельного `GET /streams` (список всех потоков) нет. Потоки кампании получаются через `GET /campaigns/{id}/streams`.

### 4.2. Схема `Stream` (ответ)

**Подтверждено спецификацией.** Основные поля:

| Поле | Тип | Примечание |
|---|---|---|
| `id` | integer | ID потока в Keitaro |
| `campaign_id` | integer | ID кампании |
| `type` | string | `forced` / `regular` / `default` (enum в `StreamObject`) |
| `name` | string | Название |
| `position` | integer | Позиция среди потоков |
| `weight` | number | Вес потока |
| `state` | string | `active` / `disabled` / `deleted` |
| `schema` | string | `landings` / `redirect` / `action` |
| `action_type` | string | Тип действия/редиректа; свободная строка |
| `action_payload` | string или object | URL или данные действия |
| `action_options` | object | Опции действия |
| `filters` | `Filter[]` | Фильтры потока |
| `offers` | `OfferStream[]` | Офферы потока |
| `landings` | `LandingStream[]` | Лендинги |
| `triggers` | `Trigger[]` | Триггеры |
| `filter_or` | boolean | Логика объединения фильтров |
| `collect_clicks` | boolean | Сохранять клики |
| `offer_selection` | string | `before_click` / `after_click` |
| `comments` | string | Комментарии |
| `updated_at` | string | Дата изменения |

### 4.3. Создание и обновление

**Подтверждено спецификацией:** `StreamRequest` требует `campaign_id`, `schema`, `type`, `name`, `action_type`. Остальные поля необязательны.

`StreamRequestPut` описан через `StreamObject`; обязательных полей в `StreamObject` нет. Таким образом, формально `PUT /streams/{id}` допускает частичное обновление.

**Подтверждено официальной документацией:** `PUT` обновляет только переданные поля. Однако **официальная документация MCP Keitaro** указывает: «When a stream is changed, the list of offers, landing pages, or filters is replaced entirely». Это относится к обновлению потока через MCP, но показывает риск: если массив `offers`/`filters` передан неполным, возможна потеря элементов. Для Admin API это поведение требует отдельной проверки.

**Вывод:** при обновлении потоков следует применять подход read-modify-write: получить текущий поток, сформировать полный массив, выполнить `PUT`. Live E2E 2026-11-24 подтвердил, что переданный массив `offers` заменяет состав целиком; read-modify-write остаётся рекомендуемым, чтобы не потерять непереданные элементы.

### 4.4. Удаление и архивация

**Подтверждено спецификацией:** `DELETE /streams/{id}` перемещает поток в архив (описание: «Moves strema to the archive»). Восстановление — `POST /streams/{id}/restore`. Архивные потоки доступны через `GET /streams/deleted`.

Для Adrobot это означает: удаление опубликованного потока в Keitaro не является физическим; при необходимости восстановления можно использовать `restore`.

### 4.5. Типы потоков и схемы

**Подтверждено спецификацией:**

- `type`: `forced`, `regular`, `default`.
- `schema`: `landings`, `redirect`, `action`.
- `state`: `active`, `disabled`, `deleted`.

**Подтверждено официальной документацией Keitaro (PHP-интерфейсы):** `Stream::getSchema()` возвращает `'redirect'`, `'action'` или `'landings'`; `getActionType()` — «Flow action or redirect type»; `getActionPayload()` — «URL or text». Это согласуется со спецификацией.

**Подтверждено официальной документацией (страница Flows):** в интерфейсе Keitaro доступны три варианта Schema: «Split of landing pages or offers», «Direct Redirect» и «Action». Спецификация содержит ровно три значения API: `landings`, `redirect`, `action`. **Live-проверка подтвердила** соответствие: `landings` — «Landing pages & offers», `redirect` — «Direct URL», `action` — «Action».

Конкретный перечень значений `action_type` спецификацией не задан: он возвращается справочником `GET /streams_actions`.

**Подтверждено live-проверкой:** `GET /stream_types` вернул три значения (`regular`, `default`, `forced`) в формате `{value, name}`; `GET /stream_schemas` — три значения (`landings`, `redirect`, `action`) в формате `{value, name, description}`; `GET /streams_actions` — 18 действий, среди них `http` (HttpRedirect, field `url`, type `redirect`). Тестовые потоки используют `action_type = http`: Geo Stream — `schema = redirect`, Offer Stream — `schema = landings`. Полные результаты — в разделе 6.4.

### 4.6. Фильтры потока

**Подтверждено спецификацией:**

`FilterStreamRequest`:

```yaml
name: string        # имя фильтра, см. GET /stream_filters
mode: string        # accept | reject
payload: string[]   # значения фильтра
id: integer         # если обновляется существующий фильтр
```

`Filter` (ответ):

```yaml
id: integer
stream_id: integer
name: string
mode: string
payload: string     # в ответе строка, в запросе массив строк
oid: string
```

Несогласованность: `payload` в ответе описан как `string`, в запросе — как массив строк. **Live-проверка** показала, что фактический ответ `Filter.payload` — массив строк (например, `["AU"]`), то есть соответствует схеме запроса, а не описанию ответа в спецификации.

**Подтверждено официальной документацией:** фильтр «Страна» принимает коды стран (примеры `RU`, `UA`, `KZ`), режимы «IS» и «IS NOT» соответствуют accept/reject: accept пропускает только указанные страны, reject исключает их.

**Подтверждено live-проверкой:** имя фильтра страны — `country`; режим — `accept`; `payload` — массив кодов стран (например, `["AU"]`); группа — `filters.groups.geo`; режимы отображаются как `IS`/`IS NOT`. Всего `GET /stream_filters` вернул 63 фильтра (см. раздел 6.4).

### 4.7. Моделирование Geo Stream и Offer Stream в терминах API

Adrobot использует два типа потоков, но Keitaro не имеет отдельного поля «Geo Stream / Offer Stream». Различие выражается настройками потока:

| Сущность Adrobot | Представление в Keitaro | Статус |
|---|---|---|
| Geo Stream | `Stream` со `schema = redirect`, `action_type = http`, `action_payload = https://google.com`, фильтром `country` | Подтверждено live-проверкой |
| Offer Stream | `Stream` со `schema = landings`, `action_type = http`, `action_payload = null`, массивом `offers` | Подтверждено live-проверкой |
| Принадлежность потока кампании | `campaign_id` | Подтверждено |
| Несколько Geo Stream в кампании | Несколько `Stream` с разными значениями фильтра `country` | Подтверждено на уровне API; уникальность GEO обеспечивается Adrobot |
| Несколько Offer Stream в кампании | Несколько `Stream` с `offers` | Подтверждено |
| Оффер в потоке | Элемент `offers` (`OfferStream` / `OfferStreamRequest`) | Подтверждено |
| Вес оффера | `share` (integer, проценты) | Подтверждено; ограничения не описаны |

**Важно:** имена потоков в тестовой кампании — `Geo` и `Offers`, а не `Flow 1`/`Flow 2`. Определять тип потока следует по `schema`, `filters` и `offers`, а не по имени.

**Оставшееся ограничение:** семантика `PUT /streams/{id}` для массивов `offers`/`filters` и правила изменения состава офферов требуют отдельной проверки.

### 4.8. Замечания

1. `GET /campaigns/{id}/streams` возвращает `Stream[]`; live-проверка показала, что `offers` и `filters` заполнены в ответе списка. Для больших кампаний полноту ответа следует проверять отдельно; fallback на `GET /streams/{id}` остаётся допустимым.
2. Пагинация для списка потоков не описана; предполагается полный список.
3. `GET /streams/search` требует `query`, но не описывает, по каким полям ищет.
4. `POST /streams/{id}/restore` документирован, но не описан в сценариях Adrobot; использовать только при необходимости.
5. `DELETE /streams/{id}` возвращает `Stream`, а не `204`; ответ можно использовать для фиксации состояния.

---

## 5. API для работы с Offers

### 5.1. Операции с глобальными Offers

**Подтверждено спецификацией:**

| Метод | Путь | Назначение | Параметры | Тело запроса | Успешный ответ |
|---|---|---|---|---|---|
| GET | `/offers` | Список офферов | Нет параметров | — | `Offer[]` |
| GET | `/offers/{id}` | Получение оффера | `id` | — | `Offer` |
| POST | `/offers` | Создание оффера | — | `OfferRequest` + `name` | `Offer` |
| PUT | `/offers/{id}` | Обновление оффера | `id` | `OfferRequest` | `Offer` |
| DELETE | `/offers/{id}/archive` | Архивация оффера | `id` | — | `Offer` |
| POST | `/offers/{id}/restore` | Восстановление оффера | `id` | — | `201`, `Offer` |
| GET | `/offers/deleted` | Архивные офферы | — | — | `Offer[]` |
| POST | `/offers/clean_archive` | Очистка архива | — | — | Без схемы |

Создание и редактирование глобальных Offers не входят в сценарии Adrobot: офферы уже существуют в Keitaro. Эти операции приведены для полноты картины и не должны реализовываться в KTR-03 без отдельной необходимости.

### 5.2. Схема `Offer` (ответ)

**Подтверждено спецификацией.** Основные поля:

| Поле | Тип | Примечание |
|---|---|---|
| `id` | integer | ID оффера |
| `name` | string | Название |
| `group_id` | integer | Группа оффера |
| `state` | string | Состояние |
| `action_type` | string | Тип действия |
| `action_payload` | string или object | URL или данные действия |
| `affiliate_network_id` | integer | Партнёрская сеть |
| `payout_value`, `payout_currency`, `payout_type` | number/string/string | Выплата |
| `country` | string[] | Страны |
| `archive` | string | ZIP-файл в base64 (не признак архивации) |
| `local_path`, `preview_path` | string | Пути к файлам |
| `notes` | string | Заметки |
| `created_at`, `updated_at` | string | Даты |

### 5.3. Связь Offer с потоком

**Подтверждено спецификацией:**

`OfferStream` (ответ):

```yaml
id: integer
stream_id: integer
offer_id: integer
state: string
share: integer      # процент трафика
created_at: string
updated_at: string
```

`OfferStreamRequest` (запрос):

```yaml
offer_id: integer   # обязателен
share: integer      # обязателен, "Percentage of Traffic Sent to This Offer"
state: string       # active | disabled
```

Ключевые выводы:

- Связь Offer с потоком хранится внутри `Stream.offers`.
- Отдельного endpoint для добавления, изменения или удаления Offer в потоке нет.
- Наиболее вероятный способ изменения состава — `PUT /streams/{id}` с массивом `offers`. Структура `offers` подтверждена live-проверкой; семантика изменения **требует проверки**: не подтверждено, заменяет ли API массив целиком, удаляет ли отсутствующие офферы и сохраняет ли офферы, не переданные в массиве.
- `share` — integer в процентах. Диапазон, сумма и правила округления не описаны.
- `state` в `OfferStreamRequest` — `active` / `disabled`. Это может быть механизмом отключения оффера без удаления из потока; семантика требует проверки.

### 5.4. Глобальные Offers и Offers в потоке

Необходимо различать:

1. **Глобальный Offer** — объект Keitaro, доступный через `GET /offers` и `GET /offers/{id}`.
2. **Offer в потоке** — элемент `Stream.offers` с `offer_id`, `share`, `state`; хранится в контексте конкретного потока.

Adrobot не должен удалять глобальный Offer при удалении оффера из потока. Сценарий Adrobot — удаление связи Offer со Stream, а не архивация глобального Offer. Операция `DELETE /offers/{id}/archive` для этого не подходит.

### 5.5. Поиск Offers

**Подтверждено спецификацией:** `GET /offers` не имеет параметров поиска, фильтрации и пагинации. `GET /offers/{id}` позволяет получить оффер по известному ID.

Для UI-селекта с поиском по номеру возможны два подхода:

- загрузить весь список `GET /offers` и искать на стороне Backend/Frontend;
- если пользователь вводит точный ID, использовать `GET /offers/{id}`.

При большом количестве офферов предпочтителен второй подход с debounce/валидацией. Окончательное решение — в KTR-05.

### 5.6. Веса Offers

**Подтверждено спецификацией:** `share` — целое число, описание «Percentage of Traffic Sent to This Offer». Ограничения (0–100, сумма 100, автоматическая нормализация) не описаны.

**Подтверждено live-проверкой:** в тестовом потоке один оффер имел `share = 100`; поведение при нескольких офферах, диапазон и правила округления не проверены (изменяющие запросы не выполнялись).

Это создаёт разрыв с требованием KTR-05 хранить дробные веса и обеспечивать сумму 100%. Варианты:

1. Хранить локально дробные значения, при Push округлять до целых с сохранением суммы 100% (например, метод наибольшего остатка).
2. Хранить локально целые проценты и распределять остаток между офферами.

Окончательное решение требует согласования и проверки фактического поведения Keitaro.

---

## 6. Stream Types, Stream Schemas, Stream Filters, Streams Actions

### 6.1. Endpoints

**Подтверждено спецификацией:**

| Endpoint | Ответ | Назначение |
|---|---|---|
| `GET /stream_types` | `StreamAction[]` | Типы потоков |
| `GET /stream_schemas` | `StreamAction[]` | Схемы потоков |
| `GET /stream_filters` | `StreamFilter[]` | Доступные фильтры |
| `GET /streams_actions` | `StreamAction[]` | Доступные действия потоков |

### 6.2. Схемы ответов

`StreamAction`:

```yaml
key: string
name: string
field: string
type: string
description: string
```

`StreamFilter`:

```yaml
value: string          # имя фильтра
tooltip: string        # описание
modes:
  accept: string
  reject: string
group: string
template: string
header_template: string
defaults: string
```

### 6.3. Ограничение спецификации и live-проверка

**Ограничение спецификации:** `docs/keitaro-api.yaml` не содержит конкретных значений `StreamAction` и `StreamFilter`; из неё нельзя достоверно узнать имена фильтров, значения `action_type` и полный перечень схем.

**Live-проверка (2026-11-20):** выполнены GET-запросы к тестовому экземпляру Keitaro. Получены все четыре справочника и данные тестовой кампании. Результаты ниже; при расхождении они имеют приоритет над неполными схемами спецификации.

### 6.4. Фактические результаты live-проверки

Все запросы — только `GET`; изменяющих операций не выполнялось. Идентификаторы кампании, потоков и офферов обезличены.

#### 6.4.1. `GET /stream_types`

HTTP 200. Формат ответа отличается от схемы `StreamAction` в спецификации:

```json
[
  {"value": "regular", "name": "Regular"},
  {"value": "default", "name": "Default"},
  {"value": "forced", "name": "Forced"}
]
```

#### 6.4.2. `GET /stream_schemas`

HTTP 200. Формат: `{value, name, description}`.

```json
[
  {"value": "landings", "name": "Landing pages & offers", "description": "streams.schemas.landings_desc"},
  {"value": "redirect", "name": "Direct URL", "description": "streams.schemas.redirect_desc"},
  {"value": "action", "name": "Action", "description": "streams.schemas.action_desc"}
]
```

#### 6.4.3. `GET /streams_actions`

HTTP 200. 18 действий. Ключевое для Adrobot — `http` (HttpRedirect):

| key | name | field | type | description |
|---|---|---|---|---|
| `http` | HttpRedirect | `url` | redirect | Recommended. Simple and the most reliable redirect (302) |
| `meta` | Meta | `url` | redirect | Redirects by using 'meta' HTML tag |
| `js` | Js | `url` | redirect | Use JS to perform redirect |
| `blank_referrer` | BlankReferrer | `url` | redirect | Redirect that doesn't send Referer |
| `curl` | Curl | `url` | redirect | Help to load external page without actual redirecting |
| `double_meta` | DoubleMeta | `url` | redirect | Two-step redirect that helps to hide the source |
| `formsubmit` | FormSubmit | `url` | redirect | The way to perform redirect with POST-data |
| `iframe` | Iframe | `url` | redirect | Show page in a iframe |
| `campaign` | ToCampaign | `campaigns` | other | Send to another campaign (duplicates clicks) |
| `status404` | Status404 | `nothing` | other | Show blank page with error '404 Not Found' |
| `show_text` | ShowText | `text` | other | Show plain text content |
| `show_html` | ShowHtml | `text` | other | Show HTML content |
| `do_nothing` | DoNothing | `nothing` | other | Just leave the user where he is now |
| `remote` | Remote | `url` | redirect | Two-step action: load content, then redirect |
| `frame` | Frame | `url` | redirect | Show page in a frameset |
| `js_for_script` | JsForScript | `url` | redirect | Use "JS redirect" instead |
| `js_for_iframe` | JsForIframe | `url` | redirect | Use "JS redirect" instead |
| `local_file` | LocalFile | `upload` | hidden | — |

Описания в таблице сокращены; полные тексты возвращает `GET /streams_actions`.

#### 6.4.4. `GET /stream_filters`

HTTP 200. 63 фильтра. Структура — `{value, tooltip, modes, group, defaults}`. Основные фильтры:

| Группа | Фильтры |
|---|---|
| `filters.groups.geo` | `country`, `region`, `city`, `isp`, `ip`, `ipv_6`, `operator`, `proxy` |
| `filters.groups.device` | `device_type`, `device_model`, `os`, `os_version`, `browser`, `browser_version`, `user_agent`, `language`, `connection_type`, `bot`, `uniqueness` |
| `filters.groups.time` | `interval`, `schedule` |
| `filters.groups.parameters` | `parameter`, `referrer`, `source`, `x_requested_with`, `keyword`, `search_engine`, `ad_campaign_id`, `creative_id`, `empty_referrer` |
| `filters.groups.sub_ids` | `sub_id_1` … `sub_id_30` |
| `filters.groups.other` | `limit`, `test`, `update_offers_by_report` |

Для `country`: `modes = {accept: "IS", reject: "IS NOT"}`, `group = "filters.groups.geo"`, `payload` — массив кодов стран.

#### 6.4.5. Тестовая кампания и её потоки

`GET /campaigns/{id}` — HTTP 200. Фактический ответ содержит `domain_id` и `domain`, а также поля, отсутствующие в схеме `Campaign`: `bypass_cache`, `group`, `traffic_loss`, `uniqueness_method`, `uniqueness_param`, `uniqueness_use_cookies`, `notes`, `position` и др.

`GET /campaigns/{id}/streams` — HTTP 200, два потока:

| Поле | Geo Stream | Offer Stream |
|---|---|---|
| `name` | `Geo` | `Offers` |
| `type` | `regular` | `regular` |
| `state` | `active` | `active` |
| `schema` | `redirect` | `landings` |
| `action_type` | `http` | `http` |
| `action_payload` | `https://google.com` | `null` |
| `filters` | `[{"name":"country","mode":"accept","payload":["AU"],...}]` | `[]` |
| `offers` | `[]` | `[{"offer_id":"<id>","state":"active","share":100}]` |
| `position` | 1 | 2 |
| `weight` | 0 | 0 |

Вывод: Geo Stream моделируется как `schema = redirect` + фильтр `country` + `action_type = http` + URL в `action_payload`; Offer Stream — как `schema = landings` + `action_type = http` + `offers` с целочисленным `share`. Имена потоков произвольны и не являются признаком типа.

---

## 7. Примеры запросов и ответов

Ниже приведены примеры. Примеры, основанные на официальной документации Keitaro, помечены отдельно. Примеры, составленные из схем, помечены как «пример на основе схемы» и не являются подтверждённым поведением.

### 7.1. Создание кампании

**Пример из официальной документации Keitaro** (упрощён):

```http
POST /admin_api/v1/campaigns
Api-Key: <api-key>
Content-Type: application/json

{
  "name": "Test Campaign X",
  "alias": "test-campaign-x"
}
```

Официальная документация указывает, что этих двух полей достаточно; остальные настройки устанавливаются по умолчанию.

С учётом требований Adrobot запрос может включать домен, группу и источник:

```json
{
  "name": "Adrobot Campaign",
  "alias": "adrobot-campaign-<local-uuid>",
  "domain_id": 1,
  "group_id": "2",
  "traffic_source_id": 3
}
```

Это **пример на основе схемы** `CampaignRequest`; конкретные значения должны выбираться пользователем или конфигурацией.

Успешный ответ — объект `Campaign`. Пример на основе схемы:

```json
{
  "id": 123,
  "name": "Adrobot Campaign",
  "alias": "adrobot-campaign-<local-uuid>",
  "type": "position",
  "state": "active",
  "group_id": 2,
  "traffic_source_id": 3,
  "cookies_ttl": 24,
  "cost_type": "CPC",
  "cost_value": 0,
  "created_at": "2026-11-20 12:00:00",
  "updated_at": "2026-11-20 12:00:00"
}
```

Поле `domain_id` отсутствует в схеме `Campaign` предоставленной спецификации, но фактический ответ его содержит (подтверждено live-проверкой).

### 7.2. Получение потоков кампании

```http
GET /admin_api/v1/campaigns/123/streams
Api-Key: <api-key>
```

Пример ответа, соответствующий фактической структуре тестового Keitaro:

```json
[
  {
    "id": 56422,
    "campaign_id": 123,
    "name": "Geo",
    "type": "regular",
    "state": "active",
    "schema": "redirect",
    "action_type": "http",
    "action_payload": "https://google.com",
    "filters": [
      {
        "id": 1,
        "name": "country",
        "mode": "accept",
        "payload": ["AU"]
      }
    ],
    "offers": []
  },
  {
    "id": 56423,
    "campaign_id": 123,
    "name": "Offers",
    "type": "regular",
    "state": "active",
    "schema": "landings",
    "action_type": "http",
    "action_payload": null,
    "filters": [],
    "offers": [
      {
        "id": 1001,
        "stream_id": 56423,
        "offer_id": 10,
        "state": "active",
        "share": 100
      }
    ]
  }
]
```

Структура и ключевые значения подтверждены live-проверкой; идентификаторы и количество офферов приведены как пример.

### 7.3. Создание Geo Stream

**Пример на основе live-структуры** тестового Keitaro:

```http
POST /admin_api/v1/streams
Api-Key: <api-key>
Content-Type: application/json

{
  "campaign_id": 123,
  "type": "regular",
  "name": "Geo",
  "schema": "redirect",
  "action_type": "http",
  "action_payload": "https://google.com",
  "filters": [
    {
      "name": "country",
      "mode": "accept",
      "payload": ["AU"]
    }
  ]
}
```

Подтверждено: endpoint, обязательные поля `campaign_id`, `type`, `name`, `schema`, `action_type`, структура `filters`; значения `schema=redirect`, `action_type=http`, фильтр `country` и `payload`-массив соответствуют фактическим данным тестового Keitaro. Сама операция создания в live-проверке не выполнялась.

### 7.4. Создание Offer Stream

**Пример на основе live-структуры** тестового Keitaro:

```http
POST /admin_api/v1/streams
Api-Key: <api-key>
Content-Type: application/json

{
  "campaign_id": 123,
  "type": "regular",
  "name": "Offers",
  "schema": "landings",
  "action_type": "http",
  "action_payload": null,
  "offers": [
    {"offer_id": 10, "share": 100, "state": "active"}
  ]
}
```

Подтверждено: структура `offers`, обязательность `offer_id`/`share`; фактические значения тестового потока — `schema=landings`, `action_type=http`, `action_payload=null`. Сама операция создания в live-проверке не выполнялась.

### 7.5. Обновление состава Offers и весов

**Наиболее вероятный способ** — `PUT /streams/{id}` с полным массивом `offers`:

```http
PUT /admin_api/v1/streams/56423
Api-Key: <api-key>
Content-Type: application/json

{
  "offers": [
    {"offer_id": 10, "share": 34, "state": "active"},
    {"offer_id": 11, "share": 33, "state": "active"},
    {"offer_id": 12, "share": 33, "state": "active"}
  ]
}
```

**Требует проверки:** заменяет ли API массив целиком; удаляются ли офферы, отсутствующие в массиве; можно ли передавать только `offers` без остальных полей потока. Live-проверка подтвердила только чтение: `share` — целое число (в тестовом потоке `100` для одного оффера). Официальная документация Admin API говорит о частичном обновлении `PUT`, а документация MCP — о полной замене списков при изменении потока; изменяющие запросы не выполнялись.

### 7.6. Получение списка Offers

```http
GET /admin_api/v1/offers
Api-Key: <api-key>
```

Пример ответа на основе схемы `Offer[]`:

```json
[
  {
    "id": 10,
    "name": "Offer 10",
    "group_id": 1,
    "state": "active",
    "action_type": "http",
    "action_payload": "https://offer.example.com",
    "country": ["US"],
    "created_at": "2026-11-20 12:00:00",
    "updated_at": "2026-11-20 12:00:00"
  }
]
```

### 7.7. Ошибка

**Подтверждено спецификацией:** базовый формат ошибки — объект с полем `error`:

```json
{
  "error": "Access denied"
}
```

Формат `406 Not Acceptable` отличается: объект, ключами которого являются имена полей, а значениями — массивы строк. Точная структура в спецификации не детализирована.

---

## 8. Форматы ошибок и ограничения API

### 8.1. Схема ошибок

**Подтверждено спецификацией:**

`Error`:

```yaml
type: object
required: [error]
properties:
  error:
    type: string
```

`406 Not Acceptable`:

```yaml
type: object
properties:
  <имя поля>:
    type: array
    items: string
```

`422 Unprocessable Entity` (только для `POST /domains/register`):

```yaml
type: object
required: [name]
properties:
  name: string
```

### 8.2. HTTP-коды

**Подтверждено спецификацией:**

| Код | Описание | Типичные ситуации |
|---|---|---|
| 200 | Успех | Большинство GET/POST/PUT/DELETE |
| 201 | Успех | Архивация кампании, восстановление оффера |
| 400 | Bad request | Некорректный запрос |
| 401 | Access denied | Неверный или отсутствующий API Key |
| 402 | Admin API is not available in that edition | Ограничение редакции Keitaro |
| 404 | Entity not found | Отсутствующий объект |
| 406 | Required fields are not acceptable | Неприемлемые значения полей |
| 422 | Unprocessable entity | Только `POST /domains/register` |
| 500 | Internal error | Ошибка на стороне Keitaro |

Несогласованности:

- `GET /campaigns/{id}` документирован только с `200`; ошибки не перечислены.
- `DELETE /campaigns/{id}` возвращает `201` и схему `Domain`.
- Создание/обновление в большинстве случаев возвращает `200`, но восстановление оффера — `201`.
- `402` — важное ограничение: Admin API может быть недоступен в используемой редакции Keitaro.

### 8.3. Ограничения

**Не подтверждено документацией:**

- ограничения частоты запросов (rate limits);
- максимальный размер запроса/ответа;
- таймауты на стороне Keitaro;
- гарантии идемпотентности;
- транзакционность;
- поведение при частичном выполнении операций;
- поддержка `If-Match`/версий объектов.

**Подтверждено официальной документацией:** существует механизм `?batch`/`?bulk`, но его семантика не описана. Использовать его в Adrobot без отдельного исследования нельзя.

**Подтверждено live-проверкой:** фактическая структура ответов может отличаться от схем спецификации: `GET /stream_types` и `GET /stream_schemas` возвращают объекты `{value, name}` (для схем также `description`) вместо `StreamAction`; `Filter.payload` — массив строк; `Campaign` содержит `domain_id`, `domain` и дополнительные поля.

### 8.4. Безопасность повторных запросов

| Операция | Безопасность повтора | Примечание |
|---|---|---|
| `GET` | Безопасно | Чтение |
| `POST /campaigns` | Не безопасно | Может создать дубликат кампании |
| `POST /streams` | Не безопасно | Может создать дубликат потока |
| `PUT /campaigns/{id}` | Условно безопасно | Идемпотентно по HTTP-семантике при полном представлении |
| `PUT /streams/{id}` | Условно безопасно | Зависит от семантики массивов и полноты представления |
| `DELETE /campaigns/{id}` | Условно безопасно | Архивация; повтор может вернуть ошибку |
| `DELETE /streams/{id}` | Условно безопасно | Архивация; повтор может вернуть ошибку |
| `PUT /streams/{id}` для Offers | Условно безопасно | Требует полного и актуального массива `offers` |

**Вывод:** при сетевой ошибке или таймауте изменяющей операции нельзя автоматически повторять запрос. Сначала нужно проверить фактическое состояние через `GET`.

---

## 9. Анализ сценария Publish

### 9.1. Последовательность

1. Пользователь создаёт кампанию локально в Adrobot.
2. Пользователь запускает Publish.
3. Backend формирует `CampaignRequest`:
   - `name`;
   - `alias`;
   - `domain_id` (если выбран);
   - `group_id` (если выбран);
   - `traffic_source_id` (если выбран).
4. Выполняется `POST /campaigns`.
5. Keitaro возвращает `Campaign` с `id`.
6. Backend сохраняет `keitaro_campaign_id` и статус публикации.

### 9.2. Что подтверждено

- `POST /campaigns` создаёт кампанию и возвращает объект с `id` — **подтверждено спецификацией**.
- Обязательные поля — `alias`, `name` — **подтверждено спецификацией и официальной документацией**.
- Домен, группа и источник передаются в запросе — **подтверждено спецификацией** (`domain_id`, `group_id`, `traffic_source_id`).
- `GET /campaigns/{id}` позволяет получить состояние кампании — **подтверждено спецификацией и live-проверкой**.
- Фактический ответ `GET /campaigns/{id}` содержит `domain_id` и `domain` — **подтверждено live-проверкой**.

### 9.3. Что не подтверждено

- Уникальность `alias` и поведение при дубликате.
- Возможность создать кампанию без `alias` (описание допускает автогенерацию, схема требует поле).
- Идемпотентность `POST /campaigns` и способ безопасного повтора.
- Автоматическое создание потоков при создании кампании.

### 9.4. Неопределённый результат

Если `POST /campaigns` завершился таймаутом или сетевым разрывом, кампания могла быть создана. Действия:

1. Не повторять `POST /campaigns` автоматически.
2. Перевести локальную публикацию в состояние `unknown`.
3. Через `GET /campaigns` с пагинацией найти кампанию по `alias` (и/или `name`).
4. Если кампания найдена — сохранить `id`, перевести в `published`.
5. Если не найдена — повторить проверку позже; только после подтверждённого отсутствия допускается повторная публикация.

Для повышения надёжности рекомендуется формировать `alias` детерминированно на основе локального UUID кампании. Это уменьшает риск коллизий при поиске. Решение требует согласования в KTR-04.

### 9.5. Ситуация «Keitaro создал кампанию, но Backend не сохранил ID»

Это частный случай неопределённого результата. Нельзя создавать кампанию повторно. Необходимо:

- сохранить признак `publication_unknown`;
- выполнить поиск по `alias`/`name`;
- при обнаружении — сохранить ID и завершить публикацию;
- при отсутствии — оставить возможность повторной проверки.

### 9.6. Параллельные Publish

API не предоставляет блокировок. Защита от параллельных запросов должна быть реализована в Adrobot: блокировка на уровне кампании (например, `SELECT ... FOR UPDATE` или отдельный флаг состояния с транзакцией). Без этого два запроса могут создать две кампании.

### 9.7. Вывод

Publish реализуем. Основные риски — отсутствие идемпотентности и неопределённость `alias`. Требуется механизм сверки через `GET /campaigns` и локальная защита от параллельных запусков.

---

## 10. Анализ сценария Fetch Streams from KT

### 10.1. Последовательность

1. Пользователь запускает Fetch.
2. Backend проверяет, что кампания опубликована и имеет `keitaro_campaign_id`.
3. Выполняется `GET /campaigns/{id}/streams`.
4. Backend получает `Stream[]` с вложенными `offers` и `filters` (наполнение подтверждено live-проверкой).
5. Выполняется сопоставление по `stream.id` и `offer_id`.
6. Локальные записи обновляются, новые добавляются.
7. Ранее синхронизированные офферы, отсутствующие в полном успешном ответе, переводятся в `removed`.

### 10.2. Что подтверждено

- Endpoint `GET /campaigns/{id}/streams` возвращает `Stream[]` — **подтверждено спецификацией и live-проверкой**.
- `Stream` содержит `offers` и `filters` — **подтверждено схемой и live-проверкой**.
- Поток содержит `campaign_id`, `type`, `name`, `schema`, `action_type`, `filters`, `offers` — **подтверждено схемой и live-проверкой**.
- Оффер в потоке содержит `offer_id`, `share`, `state` — **подтверждено схемой и live-проверкой**.

### 10.3. Результаты live-проверки

**Подтверждено live-проверкой:** `GET /campaigns/{id}/streams` вернул потоки с заполненными `filters` и `offers`. Geo Stream: `schema=redirect`, `filters=[country]`, `offers=[]`. Offer Stream: `schema=landings`, `offers` с `share`. Имена потоков (`Geo`, `Offers`) произвольны, поэтому тип определяется по `schema`, `filters` и `offers`, а не по имени.

**Остаётся проверить:** полноту ответа для больших кампаний и поведение при частичном ответе.

### 10.4. Правила архивации отсутствующих Offers

Отсутствие оффера в ответе можно трактовать как удаление только при одновременном выполнении условий:

1. HTTP-ответ успешен (`200`).
2. Получен полный список потоков кампании.
3. Для каждого потока успешно получен полный список офферов.
4. Оффер ранее имел подтверждённое состояние синхронизации (был опубликован).
5. Оффер не находится в состоянии `pending_create`.

Если запрос завершился ошибкой, таймаутом или данные неполные, отсутствующие записи нельзя переводить в `removed`.

### 10.5. Локальные изменения и конфликты

При Fetch необходимо:

- не перезаписывать локальные записи со статусами `pending_create`, `pending_update`, `pending_delete`, `failed`, `unknown` без применения правил конфликтов;
- сохранять локальные удаления и восстановления, ещё не отправленные в Keitaro;
- обновлять только те поля, которые не имеют несинхронизированных локальных изменений;
- при конфликте сохранять локальные данные и фиксировать необходимость ручного разрешения.

API не предоставляет версии объектов, ETag или временные метки изменения в достаточном объёме для автоматического разрешения конфликтов. Поэтому правила должны быть реализованы на стороне Adrobot.

### 10.6. Создание стандартных потоков

KTR-05 требует при первом Fetch создавать два стандартных потока, если их нет. Это отдельная операция записи:

- `POST /streams` для каждого потока;
- сохранение полученных `stream.id`;
- повторный Fetch или локальное заполнение.

**Не подтверждено:** создаёт ли Keitaro стандартные потоки автоматически при `POST /campaigns`. В тестовой кампании есть два потока (`Geo` и `Offers`), но создавались ли они автоматически или вручную, неизвестно.

Начальные настройки, соответствующие требованиям Adrobot, теперь известны из live-данных: Geo Stream — `schema=redirect`, `action_type=http`, `action_payload=https://google.com`, фильтр `country`; Offer Stream — `schema=landings`, `action_type=http`, `action_payload=null`, `offers`. Имена `Flow 1`/`Flow 2` не обязательны и не должны использоваться для идентификации.

### 10.7. Вывод

Fetch реализуем. Основные риски — полнота вложенных данных, отсутствие явного признака полноты и конфликты с несинхронизированными изменениями. Необходима консервативная стратегия: архивировать отсутствующие офферы только после успешного полного Fetch.

---

## 11. Анализ сценария Push to KT

### 11.1. Определение изменений

Backend должен определить локальные записи со статусами:

- `pending_create` — новый поток или новый оффер в потоке;
- `pending_update` — изменены параметры потока, вес, фиксация веса или состав офферов;
- `pending_delete` — локально удалён оффер или поток;
- `failed` / `unknown` — требуют проверки перед повторной отправкой.

### 11.2. Маппинг операций

| Локальное изменение | Вероятная операция API | Статус |
|---|---|---|
| Создание потока | `POST /streams` | Подтверждено |
| Изменение параметров потока | `PUT /streams/{id}` | Подтверждено |
| Добавление оффера в поток | `PUT /streams/{id}` с массивом `offers` | Требует проверки |
| Изменение веса оффера | `PUT /streams/{id}` с массивом `offers` | Требует проверки |
| Удаление оффера из потока | `PUT /streams/{id}` без оффера в массиве | Требует проверки |
| Восстановление оффера | `PUT /streams/{id}` с оффером в массиве | Требует проверки |
| Удаление потока | `DELETE /streams/{id}` (архивация) | Подтверждено |
| Восстановление потока | `POST /streams/{id}/restore` | Подтверждено |

### 11.3. Порядок операций

Рекомендуемый порядок:

1. Создать новые потоки (`POST /streams`) и сохранить их `id`.
2. Обновить параметры существующих потоков (`PUT /streams/{id}`).
3. Обновить состав и веса офферов (`PUT /streams/{id}` с полным массивом).
4. Удалить/архивировать потоки (`DELETE /streams/{id}`) — в последнюю очередь.

Для каждого потока операции следует выполнять последовательно, фиксируя результат после каждого запроса.

### 11.4. Частичный успех

API не предоставляет атомарной пакетной операции. Push может завершиться частично:

- поток создан, офферы не обновлены;
- часть потоков обновлена, часть — нет;
- оффер добавлен, вес не изменён и т.д.

Необходимо:

- сохранять результат каждой успешной операции сразу;
- не откатывать успешно выполненные изменения при ошибке другого объекта;
- оставлять неуспешные объекты в состоянии, позволяющем повторить отправку;
- различать подтверждённую ошибку (`4xx`/`5xx` с ответом) и неопределённый результат (таймаут, разрыв соединения).

### 11.5. Неопределённый результат

При таймауте или сетевой ошибке:

1. Не повторять изменяющий запрос автоматически.
2. Перевести объект в состояние `unknown`.
3. Проверить фактическое состояние:
   - для потока — `GET /streams/{id}` или `GET /campaigns/{id}/streams`;
   - для офферов — получить поток и сравнить `offers`.
4. Если изменение применено — зафиксировать `synced`.
5. Если не применено — разрешить повторную отправку.

Для `POST /streams` проверка сложнее: нужно найти поток по совокупности признаков (`campaign_id`, `name`, `schema`, `action_type`, `filters`, `offers`). Уникальность имени не подтверждена, поэтому возможны коллизии. Рекомендуется использовать детерминированные имена или дополнительные признаки.

### 11.6. Повторный Push

Повторный Push не должен:

- повторно создавать уже созданные потоки;
- повторно добавлять уже добавленные офферы;
- повторно применять уже применённые веса;
- удалять объекты, которые уже удалены.

Это обеспечивается локальными статусами синхронизации и проверкой фактического состояния перед повтором.

### 11.7. Вывод

Push реализуем, но требует:

- подтверждения семантики `PUT /streams/{id}` для массивов;
- стратегии read-modify-write;
- пошаговой фиксации результатов;
- проверки состояния после неопределённых результатов;
- преобразования дробных весов в целые `share`.

---

## 12. Анализ сценария Cancel

### 12.1. Природа операции

Cancel — полностью локальная операция Adrobot. В Keitaro API нет операции отмены. Cancel не должен изменять уже опубликованные данные.

### 12.2. Что нужно для реализации

Чтобы вернуть локальное состояние к последнему синхронизированному, необходимо хранить:

- последний синхронизированный состав офферов потока;
- веса и признаки фиксации;
- архивное состояние офферов;
- параметры потоков (name, filters, schema, action_type и т.д.);
- состояние синхронизации каждой записи.

Варианты хранения:

1. Отдельные поля `last_synced_*` в таблицах.
2. Снимок состояния в `JSONB` (например, `synced_snapshot`).
3. История изменений с отметкой «синхронизировано».

Выбор — за KTR-05. Для KTR-01 важно зафиксировать: без сохранения предыдущего состояния Cancel невозможен.

### 12.3. Сценарии отмены

| Ситуация | Действие Cancel |
|---|---|
| Новый локальный оффер (`pending_create`) | Удалить локальную запись |
| Локальное удаление опубликованного оффера (`pending_delete`) | Вернуть оффер в активное состояние |
| Локальное восстановление оффера | Вернуть архивное состояние |
| Изменён вес / Pin | Восстановить последние синхронизированные значения |
| Изменены параметры потока | Восстановить последние синхронизированные значения |
| Изменения уже подтверждены Keitaro | Не отменять |

### 12.4. Ограничение

Cancel не может отменить изменения, уже применённые в Keitaro. Если Push частично выполнился, отменяются только локальные несинхронизированные изменения; подтверждённые изменения остаются.

---

## 13. Сопоставление требований Adrobot с возможностями Keitaro API

| Требование Adrobot | Возможность API | Endpoint | Статус | Примечание |
|---|---|---|---|---|
| Создать кампанию локально | Не требуется | — | Локально | Keitaro не вызывается |
| Опубликовать кампанию | Создание кампании | `POST /campaigns` | Подтверждено | Требуются `alias`, `name` |
| Настроить домен кампании | `domain_id` в запросе | `POST /campaigns` | Подтверждено (live) | В схеме ответа `domain_id` нет, но фактический ответ его содержит |
| Настроить группу кампании | `group_id` в запросе | `POST /campaigns` | Подтверждено | Тип в запросе — string, в ответе — integer |
| Настроить источник трафика | `traffic_source_id` | `POST /campaigns` | Подтверждено | — |
| Получить ID созданной кампании | Поле `id` в ответе | `POST /campaigns` | Подтверждено | — |
| Получить актуальное состояние кампании | `GET /campaigns/{id}` | `GET /campaigns/{id}` | Подтверждено | Ошибки не описаны |
| Создать Geo Stream | Создание потока | `POST /streams` | Подтверждено (live) | `schema=redirect`, `action_type=http`, фильтр `country` |
| Не более одного Geo Stream с одинаковым GEO | Ограничение Adrobot | — | Локально | API не проверяет уникальность GEO |
| Создать Offer Stream | Создание потока с `offers` | `POST /streams` | Подтверждено (live) | `schema=landings`, `action_type=http`, `offers` с `share` |
| Несколько Geo Stream в кампании | Несколько потоков | `POST /streams` | Подтверждено | Уникальность GEO — на стороне Adrobot |
| Несколько Offer Stream в кампании | Несколько потоков | `POST /streams` | Подтверждено | — |
| Получить потоки кампании | Список потоков | `GET /campaigns/{id}/streams` | Подтверждено (live) | `filters` и `offers` заполнены на тестовой кампании |
| Получить поток по ID | Получение потока | `GET /streams/{id}` | Подтверждено | — |
| Изменить параметры потока | Обновление потока | `PUT /streams/{id}` | Подтверждено | Семантика массивов требует проверки |
| Удалить/архивировать поток | Архивация | `DELETE /streams/{id}` | Подтверждено | — |
| Восстановить поток | Восстановление | `POST /streams/{id}/restore` | Подтверждено | — |
| Получить справочники потоков | `GET /stream_types`, `/stream_schemas`, `/stream_filters`, `/streams_actions` | — | Подтверждено (live) | Форматы ответов см. 6.4 |
| Получить глобальные Offers | Список офферов | `GET /offers` | Подтверждено | Нет поиска и пагинации |
| Получить Offer по ID | Получение оффера | `GET /offers/{id}` | Подтверждено | — |
| Получить Offers потока | Вложенный массив `Stream.offers` | `GET /campaigns/{id}/streams` | Подтверждено (live) | `offers` заполнены на тестовой кампании |
| Добавить Offer в поток | Нет отдельного endpoint | `PUT /streams/{id}` | Требует проверки | Предположительно полный массив `offers` |
| Удалить Offer из потока | Нет отдельного endpoint | `PUT /streams/{id}` | Требует проверки | Не удалять глобальный Offer |
| Изменить вес Offer | `share` в `offers` | `PUT /streams/{id}` | Частично | `share` — integer; ограничения не описаны |
| Обнаружить Offer, удалённый в Keitaro | Сравнение `Stream.offers` | `GET /campaigns/{id}/streams` | Подтверждено (live) | Структура подтверждена; только после полного успешного Fetch |
| Выбрать Offer для добавления | Список офферов | `GET /offers`, `GET /offers/{id}` | Подтверждено | Поиск на стороне Adrobot |
| Отменить неопубликованные изменения | Нет API | — | Локально | Нужен снимок последнего синхронизированного состояния |
| Частичная синхронизация | Нет атомарных пакетных операций | — | Требует проверки | `?batch`/`?bulk` не описаны |
| Повторная синхронизация после ошибок | Проверка через `GET` | `GET /streams/{id}`, `GET /campaigns/{id}/streams` | Подтверждено | Нет ключей идемпотентности |
| Автоматическая синхронизация | Не требуется | — | — | Запрещена архитектурой |

---

## 14. Неподтверждённые возможности и открытые вопросы

### 14.1. Вопросы по API

1. **Имя фильтра страны.** Решено live-проверкой: `country` (раздел 6.4.4).
2. **Формат payload фильтра страны.** Решено live-проверкой: массив строк, например `["AU"]`; в ответе `Filter.payload` также массив, несмотря на описание `string` в спецификации.
3. **`action_type` для редиректа на Google.** Решено live-проверкой: `http` (HttpRedirect), `action_payload` — URL.
4. **`schema` и `action_type` для Offer Stream.** Решено live-проверкой: `schema=landings`, `action_type=http`, `action_payload=null`.
5. **Семантика `PUT /streams/{id}` для массивов.** Решено live E2E 2026-11-24: переданный массив `offers` заменяет состав целиком; отсутствующий в массиве Offer удаляется; ответ содержит полный состав. Переданные `share` применяются. См. раздел 16.
6. **Добавление/удаление Offer в потоке.** Решено live E2E 2026-11-24: отдельного endpoint нет; Offer добавляется и удаляется через полный массив `offers` в `PUT /streams/{id}`. См. раздел 16.
7. **Ограничения `share`.** Частично решено live E2E 2026-11-24: проверены `100`, `50/50` и `60/40`; значения применяются как целые проценты. Диапазон, сумма, отличная от 100, и округление для произвольных дробных весов не проверены.
8. **Автоматическое создание потоков при создании кампании.** Тестовый стенд не создаёт потоки автоматически; Adrobot создаёт Geo Stream и Offer Stream явно через `POST /streams`, и это подтверждено live E2E 2026-11-24. Поведение реального Keitaro при создании кампании без потоков не перепроверялось.
9. **Уникальность `alias` кампании.** Live E2E 2026-11-24 подтвердил, что переданный `alias` сохраняется в ответе и в `GET /campaigns`. Уникальность при коллизии и поведение при повторном alias не проверялись.
10. **`domain_id` в ответе кампании.** Решено live-проверкой: фактический ответ содержит `domain_id` и `domain`; схема спецификации неполная.
11. **Полнота `GET /campaigns/{id}/streams`.** Live E2E 2026-11-24 подтвердил, что для кампании с двумя потоками `offers` и `filters` заполнены. Для больших кампаний полноту нужно проверять отдельно.
12. **Пагинация и размер списков.** Пагинация есть только у `GET /campaigns`; тестовый стенд 2026-11-24 принимает `offset`/`limit`. Для `GET /offers` и потоков пагинация не описана; стенд возвращает полный список Offers.
13. **Rate limits, таймауты, размеры запросов.** Не документированы.
14. **Идемпотентность и транзакции.** Не документированы.
15. **Пакетные операции `?batch`/`?bulk`.** Упоминаются официально, но не описаны в OpenAPI.
16. **Поведение `GET /campaigns/{id}` при отсутствии кампании.** Ошибки не описаны.
17. **Формат `406 Not Acceptable`.** Схема в спецификации обобщённая.
18. **Ограничение редакции Keitaro (402).** Admin API может быть недоступен; требуется учитывать при развёртывании.
19. **Различия версий и неполнота спецификации.** Live-проверка подтвердила расхождения: `stream_types` и `stream_schemas` возвращают `{value, name}` вместо `StreamAction`; `Filter.payload` — массив; `Filter.oid` тестовый стенд 2026-11-24 возвращает числом, хотя спецификация описывает строкой; `Campaign` содержит `domain_id` и дополнительные поля. Официальная документация упоминает Bearer-авторизацию и `?batch`, которых нет в спецификации.
20. **Имена потоков.** Live-имена — `Geo` и `Offers`, а не `Flow 1`/`Flow 2`; имена не должны использоваться для определения типа потока.

### 14.2. Вопросы вне API, влияющие на интеграцию

Эти вопросы не решаются в KTR-01 и должны быть согласованы до KTR-04/KTR-05:

1. ~~Количество Geo Stream в кампании: `CLAUDE.md` говорит об одном, `clarifications.md` и KTR-05 — о нескольких с уникальным GEO.~~ **Решено (2026-11-22):** при создании кампании создаётся один Geo Stream; дополнительные потоки Campaign Editor не создаёт. Модель данных и `Fetch` допускают несколько Geo Stream с уникальным GEO.
2. ~~Роль входных GEO и offer ID в Campaign Creator: сохранять ли их в кампании для настройки стандартных потоков.~~ **Решено:** `geo_code` хранится в Geo Stream, `keitaro_offer_id` — в `streams_offers`; таблица `campaigns` их не хранит.
3. ~~Источник значений домена, группы и источника трафика: выбор пользователя, конфигурация или первые доступные.~~ **Решено:** Frontend принимает числовые ID от пользователя; отдельные справочники Backend не предоставляет.
4. Создание стандартных потоков при Fetch: Backend восстанавливает отсутствующие потоки через `POST /streams` по локальным данным; live E2E 2026-11-24 выполнялся с существующими потоками, ветка восстановления отсутствующего потока live не проверена.
5. ~~Тип весов: дробные локально с округлением при Push или целые проценты.~~ **Решено:** веса хранятся локально с точностью 0.0001, при Push преобразуются в целочисленные `share`; закреплённые веса сохраняются.
6. ~~Объём Stream CRUD в KTR-05: только Fetch и управление офферами или полноценное локальное создание/редактирование потоков.~~ **Решено (2026-11-22):** Campaign Editor не выполняет CRUD потоков; при создании кампании создаются два стартовых потока (KTR-04), далее выполняются только операции с Offers внутри существующих потоков.
7. ~~Отсутствующий `docs/campaign-editor-specification.md`, необходимый для KTR-06/KTR-07.~~ **Решено:** спецификация создана.

---

## 15. Рекомендации по реализации интеграции

### 15.1. Методы `KeitaroClient`

Для KTR-03 достаточно следующих методов (реализовывать только подтверждённые операции):

**Кампании:**

- `get_campaigns(offset, limit)` → список кампаний;
- `get_campaign(campaign_id)` → кампания;
- `create_campaign(payload)` → созданная кампания;
- `update_campaign(campaign_id, payload)` — только если потребуется KTR-04/KTR-05.

**Потоки:**

- `get_campaign_streams(campaign_id)` → список потоков;
- `get_stream(stream_id)` → поток;
- `create_stream(payload)` → созданный поток;
- `update_stream(stream_id, payload)` → обновлённый поток;
- `delete_stream(stream_id)` → архивированный поток;
- `restore_stream(stream_id)` — при необходимости;
- `get_stream_types()`, `get_stream_schemas()`, `get_stream_filters()`, `get_streams_actions()` — справочники.

**Офферы:**

- `get_offers()` → список офферов;
- `get_offer(offer_id)` → оффер.

**Справочники для создания кампании:**

- `get_domains()`;
- `get_groups(type)` (для кампаний — `type=campaigns`);
- `get_traffic_sources()`.

Методы создания/редактирования глобальных Offers, лендингов, affiliate networks, отчётов и статистики в KTR-03 не нужны.

**Live-проверка уточнила форматы справочников:** `get_stream_types()` и `get_stream_schemas()` должны возвращать список объектов `{value, name}` (для схем также `description`), а не `StreamAction`; `get_streams_actions()` возвращает `StreamAction`; `get_stream_filters()` — `StreamFilter`. Клиентские Pydantic-схемы должны соответствовать фактическим ответам.

**Проверенные значения для Geo/Offer Stream:**

- Geo Stream: `schema="redirect"`, `action_type="http"`, `action_payload="https://google.com"`, `filters=[{"name":"country","mode":"accept","payload":["AU"]}]`, `offers=[]`.
- Offer Stream: `schema="landings"`, `action_type="http"`, `action_payload=null`, `offers=[{"offer_id": <id>, "share": 100, "state": "active"}]`.
- Имена потоков произвольны; не использовать `Flow 1`/`Flow 2` как признак типа.

### 15.2. Конфигурация клиента

- Базовый URL Keitaro — из переменной окружения.
- API Key — из переменной окружения, только Backend.
- Timeout — настраиваемый.
- HTTP-клиент — HTTPX с переиспользованием соединений.
- Логирование: метод, путь, статус, длительность; без API Key и тел с секретами.

### 15.3. Обработка ошибок

Разделять:

- ошибки конфигурации (нет URL/ключа);
- сетевые ошибки и таймауты;
- HTTP-ошибки Keitaro с разбором статуса и тела;
- ошибки формата ответа;
- неопределённый результат изменяющей операции.

Для неопределённого результата исключение должно содержать признак `unknown_outcome`, чтобы бизнес-сервис не выполнял слепой повтор.

### 15.4. Стратегия сверки

- **Publish:** после неопределённого результата искать кампанию через `GET /campaigns` по `alias`/`name`; не повторять `POST` до подтверждённого отсутствия.
- **Push:** после неопределённого результата получать поток и сравнивать фактическое состояние с целевым; повторять только при подтверждённом расхождении.
- **Fetch:** считать ответ полным только при успешном `200`; не архивировать отсутствующие офферы при ошибке или неполных данных.

### 15.5. Fetch

1. `GET /campaigns/{id}/streams`.
2. При необходимости — `GET /streams/{id}` для каждого потока, если вложенные данные неполные.
3. Сопоставление по `stream.id`.
4. Для офферов — сопоставление по `offer_id` в контексте потока.
5. Обновление только синхронизированных полей.
6. Архивирование отсутствующих офферов только после полного успешного Fetch.

### 15.6. Push

1. Собрать pending-операции.
2. Создать новые потоки (`POST /streams`), сохранить ID.
3. Для каждого потока получить актуальное состояние (`GET /streams/{id}`).
4. Сформировать полный массив `offers` с учётом локальных изменений и весов.
5. Выполнить `PUT /streams/{id}`.
6. Зафиксировать результат по каждому объекту.
7. При ошибке — сохранить локальные изменения и статус `failed`/`unknown`.
8. Не повторять успешные операции.

### 15.7. Веса

- Локально хранить значения с достаточной точностью (например, `NUMERIC`).
- Для отображения использовать проценты.
- При Push преобразовывать в целые `share` с сохранением суммы 100% (метод наибольшего остатка или согласованное правило).
- Зафиксированные веса (`Pin`) не пересчитывать.
- Ограничения Keitaro на `share` проверить до реализации.

### 15.8. Cancel

- Хранить последнее синхронизированное состояние потоков и офферов.
- Для новых локальных записей — физическое удаление.
- Для опубликованных — восстановление предыдущих значений.
- Не отправлять запросы в Keitaro.

### 15.9. Тестирование

- Все тесты `KeitaroClient` — с mock HTTP, без реального Keitaro.
- Использовать фикстуры фактических ответов `GET /stream_types`, `GET /stream_schemas`, `GET /stream_filters`, `GET /streams_actions`, `GET /campaigns/{id}/streams`, полученные с разрешённого экземпляра (раздел 6.4), либо явно помеченные синтетические фикстуры.
- Проверять: URL, заголовок `Api-Key`, query-параметры, JSON-тело, коды ошибок, таймауты, некорректный JSON, отсутствие ключа в логах.
- Проверять бизнес-сценарии: Publish, Fetch, Push, Cancel, частичный успех, неопределённый результат.

### 15.10. Порядок реализации

1. KTR-03: клиент с подтверждёнными методами и обработкой ошибок.
2. KTR-04: Publish с защитой от дубликатов и сверкой.
3. KTR-05: Fetch/Push/Cancel с read-modify-write и локальными снимками.
4. Discovery справочников выполнен в KTR-01 (раздел 6.4). Перед KTR-03 зафиксировать фактические ответы как фикстуры; перед KTR-05 проверить изменяющую семантику `PUT /streams/{id}` и правила `share` на тестовом Keitaro.

---

## 16. Live-проверка 2026-11-24: новый тестовый стенд и полный E2E

### 16.1. Стенд и доступ

- Admin API: `https://keitaro-for-tests.etolegko.com/admin_api/v1`, авторизация через заголовок `Api-Key`.
- Стенд реализует подмножество Admin API: кампании, потоки, Offers (только чтение), группы, домены и источники трафика (только чтение). Справочники `/stream_types`, `/stream_schemas`, `/stream_filters`, `/streams_actions` отсутствуют.
- `DELETE /streams/{id}` и `DELETE /campaigns/{id}` на стенде удаляют объект физически; архива и `restore` нет. Adrobot эти операции не использует.
- Тестовые данные: 170 Offers (18001–18170), домен 1813, группа кампаний 10332, источник 836. Кампаний у ключа изначально не было.
- `httpx` и `curl` получают HTTP 200. Python `urllib` получает Cloudflare Error 1010 (блокировка по user-agent), поэтому live-проверки выполнялись через `httpx`/`curl`.

### 16.2. Read-only проверки

Через `KeitaroClient` успешно получены и провалидированы:

- `GET /offers` — 170 записей; `GET /offers/18001` — Offer;
- `GET /domains` — домен 1813;
- `GET /groups?type=campaigns` — группа 10332;
- `GET /traffic_sources` — источник 836;
- `GET /campaigns` — пустой список; параметры `offset` и `limit` принимаются.

Текущие Pydantic-модели приняли ответы без изменений.

### 16.3. Клиентский smoke-тест

Через реальный `KeitaroClient` создана и удалена тестовая кампания:

- `POST /campaigns` — `alias` сохранён, `domain_id`, `group_id` и `traffic_source_id` приняты, `group_id` передан строкой;
- `POST /streams` Geo Stream — `type=regular`, `schema=redirect`, `action_type=http`, `action_payload=https://google.com`, фильтр `country`; ответ содержит `filters` и `offers`;
- `POST /streams` Offer Stream — `type=regular`, `schema=landings`, `action_payload=null`, `action_type=http`, `filters=[]`, `offers=[...]`; ответ содержит `offers`;
- `GET /campaigns/{id}/streams` и `GET /streams/{id}` — полные вложенные `filters` и `offers`;
- `PUT /streams/{id}` — массив `offers` заменяет состав целиком, Offer, исключённый из массива, удаляется, `share` применяется;
- `DELETE /campaigns/{id}` — HTTP 200, повторный `GET` — 404.

### 16.4. Полный E2E через Backend API и PostgreSQL

Окружение: отдельная БД `adrobot_e2e`, миграции `0001–0005`, временный Backend на свободном порту, `KEITARO_CLIENT=keitaro_client`, `CAMPAIGN_AUTO_PUBLISH=false`. Рабочая БД `adrobot` не использовалась.

| Шаг | Результат |
|---|---|
| Health и `/offers` через Backend | Backend healthy, PostgreSQL доступен, Offer 18001 найден |
| Создание кампании | Локально создана кампания, 2 потока, Offer 18001 в `pending_create` |
| Publish | Remote campaign и оба потока созданы, offers `[(18001, 100)]`, Geo-фильтр `CL`; alias, домен, группа и источник сохранены |
| Campaign Editor | `editor_status=synced`, pending changes нет |
| ADD Offer 18002 | Локально `pending_create`, веса 50/50 |
| Push | `success`, remote offers `[(18001, 50), (18002, 50)]` |
| REMOVE Offer 18002 + Push | Remote offers `[(18001, 100)]`, Offer 18002 локально `removed` |
| Fetch | `warnings=[]`, состояние synced, состав совпадает |
| BRING BACK 18002 + Push | Remote offers снова `[(18001, 50), (18002, 50)]`, Offer 18002 `synced` |
| ADD Offer 18003 + Cancel | Локально снова 50/50, Offer 18003 удалён, remote не изменён |
| Прямое удаление 18002 в Keitaro + Fetch | Fetch обнаружил удаление: Offer 18002 локально `removed`/archived, Offer 18001 вес 100 |

После E2E: remote-кампания удалена (`DELETE` → 200, `GET` → 404), кампаний на стенде 0; временные БД `adrobot_e2e` и `adrobot_test` удалены; PostgreSQL и временный Backend остановлены.

### 16.5. Обнаруженный дефект и исправление

Стенд возвращает `filters[].oid` числом, тогда как спецификация описывает его строкой. Модель `KeitaroFilter.oid: str | None` отклоняла такой ответ:

```text
filters.0.oid
  Input should be a valid string [type=string_type, input_value=56, input_type=int]
```

Последствия:

- `POST /streams` Geo Stream фактически создавал поток, но клиент не мог разобрать ответ. `KeitaroResponseError` для POST имеет `unknown_outcome=True`, поэтому Publish мог перевести кампанию в `publication_unknown`, хотя поток уже создан.
- `GET /campaigns/{id}/streams` не проходил валидацию для любого потока с фильтром страны, что ломало Fetch и reconcile.

Исправление: в `KeitaroFilter` добавлен before-validator, приводящий `int` к `str`; строки и `None` не меняются. Добавлены регрессионные тесты в `backend/tests/test_keitaro_schemas.py` и `backend/tests/test_keitaro_client.py`. После исправления клиентский smoke-тест повторён: Geo Stream, список потоков и PUT проходят валидацию.

### 16.6. Результаты проверок

- `pytest -q` с `TEST_DATABASE_URL` на PostgreSQL: **182 passed**.
- `ruff check .`: все проверки пройдены.
- Лог временного Backend: ошибок, предупреждений и traceback нет.

### 16.7. Что осталось непроверенным

- UI-сценарий в браузере: E2E выполнялся через Backend API, Frontend не управлялся браузером.
- Live-обработка частичных ошибок, таймаутов и `unknown_outcome`.
- Поведение `state=disabled` и его отличие от отсутствия Offer в массиве.
- Большие кампании и полнота `GET /campaigns/{id}/streams` при большом числе потоков.
- `CAMPAIGN_AUTO_PUBLISH=true` live.
- Уникальность `alias` при коллизии и автоматическое создание потоков реальным Keitaro.
- Ветка Fetch с восстановлением отсутствующего потока.

---

## Приложение A. Полная инвентаризация endpoints

**Подтверждено спецификацией:** всего 87 путей и 119 операций. Все операции защищены схемой `ApiKeyAuth`. Ниже приведён полный перечень путей и поддерживаемых HTTP-методов; детально исследованные группы описаны в разделах 3–6.

| Группа | Endpoint | Методы |
|---|---|---|
| Affiliate networks | `/affiliate_networks` | GET, POST |
| Affiliate networks | `/affiliate_networks/{id}` | GET, PUT, DELETE |
| Affiliate networks | `/affiliate_networks/{id}/clone` | POST |
| Affiliate networks | `/affiliate_networks/{id}/restore` | POST |
| Affiliate networks | `/affiliate_networks/clean_archive` | POST |
| Affiliate networks | `/affiliate_networks/deleted` | GET |
| Bot list | `/botlist` | GET, PUT, DELETE |
| Bot list | `/botlist/add` | POST |
| Bot list | `/botlist/exclude` | POST |
| Campaigns | `/campaigns` | GET, POST |
| Campaigns | `/campaigns/{id}` | GET, PUT, DELETE |
| Campaigns | `/campaigns/{id}/clone` | POST |
| Campaigns | `/campaigns/{id}/disable` | POST |
| Campaigns | `/campaigns/{id}/enable` | POST |
| Campaigns | `/campaigns/{id}/restore` | POST |
| Flows (Streams) | `/campaigns/{id}/streams` | GET |
| Campaigns | `/campaigns/{id}/update_costs` | POST |
| Campaigns | `/campaigns/clean_archive` | POST |
| Campaigns | `/campaigns/deleted` | GET |
| Clean stats | `/clicks/clean` | POST |
| Clicks | `/clicks/log` | POST |
| Clicks | `/clicks/update_costs` | POST |
| Conversions | `/conversions/log` | POST |
| Domains | `/domains` | GET, POST |
| Domains | `/domains/{id}` | GET, PUT, DELETE |
| Domains | `/domains/{id}/check` | POST |
| Domains | `/domains/{id}/restore` | POST |
| Domains | `/domains/clean_archive` | POST |
| Domains | `/domains/deleted` | GET |
| Domains | `/domains/ip` | GET |
| Domains | `/domains/register` | POST |
| Groups | `/groups` | GET, POST |
| Groups | `/groups/{id}` | PUT |
| Groups | `/groups/{id}/delete` | DELETE |
| Third-party integrations | `/integrations/facebook` | GET, POST |
| Third-party integrations | `/integrations/facebook/{id}` | GET, PUT, DELETE |
| Third-party integrations | `/integrations/facebook/{id}/campaign` | GET, POST, DELETE |
| Landing pages | `/landing_pages` | GET, POST |
| Landing pages | `/landing_pages/{id}` | GET, PUT, DELETE |
| Landing pages | `/landing_pages/{id}/add_file` | POST |
| Landing pages | `/landing_pages/{id}/clone` | PUT |
| Landing pages | `/landing_pages/{id}/download` | GET |
| Landing pages | `/landing_pages/{id}/get_file` | GET |
| Landing pages | `/landing_pages/{id}/get_structure` | GET |
| Landing pages | `/landing_pages/{id}/remove_file` | DELETE |
| Landing pages | `/landing_pages/{id}/restore` | POST |
| Landing pages | `/landing_pages/{id}/update_file` | PUT |
| Landing pages | `/landing_pages/clean_archive` | POST |
| Landing pages | `/landing_pages/deleted` | GET |
| Logs | `/logs/{type}` | GET, DELETE |
| Logs | `/logs/types` | POST |
| Offers | `/offers` | GET, POST |
| Offers | `/offers/{id}` | GET, PUT |
| Offers | `/offers/{id}/add_file` | POST |
| Offers | `/offers/{id}/archive` | DELETE |
| Offers | `/offers/{id}/clone` | POST |
| Offers | `/offers/{id}/download` | GET |
| Offers | `/offers/{id}/get_file` | GET |
| Offers | `/offers/{id}/get_structure` | GET |
| Offers | `/offers/{id}/remove_file` | DELETE |
| Offers | `/offers/{id}/restore` | POST |
| Offers | `/offers/{id}/update_file` | PUT |
| Offers | `/offers/clean_archive` | POST |
| Offers | `/offers/deleted` | GET |
| Reports | `/report/build` | POST |
| Reports | `/report/labels` | GET, POST |
| Flows (Streams) | `/stream_filters` | GET |
| Flows (Streams) | `/stream_schemas` | GET |
| Flows (Streams) | `/stream_types` | GET |
| Flows (Streams) | `/stream/{id}/events` | GET |
| Flows (Streams) | `/streams_actions` | GET |
| Flows (Streams) | `/streams` | POST |
| Flows (Streams) | `/streams/{id}` | GET, PUT, DELETE |
| Flows (Streams) | `/streams/{id}/disable` | POST |
| Flows (Streams) | `/streams/{id}/enable` | POST |
| Flows (Streams) | `/streams/{id}/restore` | POST |
| Flows (Streams) | `/streams/clean_archive` | POST |
| Flows (Streams) | `/streams/deleted` | GET |
| Flows (Streams) | `/streams/search` | GET |
| Traffic sources | `/traffic_sources` | GET, POST |
| Traffic sources | `/traffic_sources/{id}` | GET, PUT, DELETE |
| Traffic sources | `/traffic_sources/{id}/clone` | POST |
| Traffic sources | `/traffic_sources/clean_archive` | POST |
| Users | `/users` | GET, POST |
| Users | `/users/{id}` | GET, PUT, DELETE |
| Users | `/users/{id}/access` | PUT |
| Users | `/users/clean_archive` | POST |

## Источники и дата проверки

- `docs/keitaro-api.yaml` — предоставленная спецификация (OpenAPI 3.0.0).
- Keitaro Admin API: <https://docs.keitaro.io/en/development/admin-api.html> (проверено 2026-11-20).
- Keitaro Filters: <https://docs.keitaro.io/en/campaigns-and-streams/filtering.html> (проверено 2026-11-20).
- Keitaro PHP interfaces: <https://docs.keitaro.io/en/development/php-interfaces.html> (проверено 2026-11-20).
- Keitaro Flows: <https://docs.keitaro.io/en/campaigns-and-streams/streams.html> (проверено 2026-11-20).
- Keitaro MCP: <https://docs.keitaro.io/en/settings/mcp.html> (проверено 2026-11-20).
- Keitaro OpenAPI: <https://admin-api.docs.keitaro.io/openapi.json> (проверено 2026-11-20).
- Live-проверка тестового Keitaro (только GET), 2026-11-20 — результаты в разделе 6.4.
- Live smoke и полный E2E тестового стенда Keitaro, 2026-11-24 — раздел 16.
