# KeitaroClient: документация компонента

## 1. Назначение

`KeitaroClient` — инфраструктурный компонент Backend Adrobot для технического
взаимодействия с Keitaro Admin API.

Компонент отвечает за:

- формирование HTTP-запросов к Keitaro;
- передачу заголовка авторизации `Api-Key`;
- передачу query-параметров и JSON-тел запросов;
- разбор JSON-ответов;
- проверку ответов по Pydantic-схемам;
- единообразную обработку HTTP-ошибок, сетевых ошибок и таймаутов;
- логирование запросов без секретов;
- различение подтверждённого отказа Keitaro и неопределённого результата
  изменяющей операции.

`KeitaroClient` не содержит бизнес-логики Adrobot: правил Geo Stream и
Offer Stream, состояний синхронизации, публикации кампаний, Fetch, Push и
Cancel. Эти правила реализуются в сервисном слое.

## 2. Расположение в структуре Backend

```text
backend/app/
├── api/
│   └── dependencies.py          # get_keitaro_client
├── clients/
│   ├── keitaro_client.py        # KeitaroClient и create_keitaro_client
│   ├── keitaro_errors.py        # иерархия исключений
│   └── keitaro_schemas.py       # Pydantic-модели Keitaro API
└── main.py                      # создание и закрытие клиента в lifespan
```

Внешние модели Keitaro находятся отдельно от Pydantic-схем Backend API
Adrobot и не смешиваются с внутренними моделями.

## 3. Конфигурация подключения

Настройки загружаются из переменных окружения через `app.core.config.Settings`.

| Переменная | Назначение | Значение по умолчанию |
|---|---|---|
| `KEITARO_CLIENT` | Клиент: `keitaro_client` или `keitaro_client_local` | `keitaro_client` |
| `KEITARO_BASE_URL` | Адрес трекера Keitaro | — |
| `KEITARO_API_KEY` | API Key Keitaro | — |
| `KEITARO_TIMEOUT` | Таймаут HTTP-запросов, секунды | `30` |

`KEITARO_BASE_URL` может содержать:

- адрес трекера: `https://tracker.example`;
- полный адрес Admin API: `https://tracker.example/admin_api/v1`.

Если путь `/admin_api/v1` отсутствует, клиент добавляет его автоматически.
Завершающий слэш нормализуется.

Если не заданы ни `KEITARO_BASE_URL`, ни `KEITARO_API_KEY`, приложение
запускается без клиента Keitaro. Попытка получить клиент через
`get_keitaro_client` в этом случае приводит к `KeitaroConfigurationError`.
Если задан только один из двух параметров, это также считается ошибкой
конфигурации.

`KEITARO_API_KEY` хранится в `SecretStr`, не передаётся во Frontend, не
включается в ответы Backend API, не выводится в логи и не попадает в Git.

### 3.1. Локальный режим без Keitaro

Для разработки и ручной проверки Frontend без доступного Keitaro используется
in-memory имитатор:

```dotenv
KEITARO_CLIENT=keitaro_client_local
```

В этом режиме `KEITARO_BASE_URL` и `KEITARO_API_KEY` не требуются. Фабрика
`create_keitaro_client` возвращает `KeitaroClientLocal`, который реализует тот
же контракт `KeitaroClientProtocol`, что и реальный клиент:

- HTTP-запросы не выполняются;
- кампании, потоки, связи Offers и фильтры хранятся в памяти процесса;
- предзаполнены глобальные Offers с ID 101–110 и справочники;
- `update_stream` заменяет массивы `offers`/`filters`, сохраняя ID существующих
  связей Offers;
- отсутствующие сущности возвращают подтверждённую HTTP 404;
- состояние сбрасывается при перезапуске Backend.

Имитируются успешные сценарии и 404. Таймауты и HTTP 5xx не имитируются:
ошибочные сценарии Frontend проверяются через mock-ответы API.

Возврат к реальному API:

```dotenv
KEITARO_CLIENT=keitaro_client
```

## 4. Авторизация

Используется подтверждённая схемой `ApiKeyAuth` авторизация через
HTTP-заголовок:

```http
Api-Key: <api-key>
```

Заголовок устанавливается один раз при создании `httpx.AsyncClient` и
автоматически передаётся во всех запросах клиента.

## 5. Жизненный цикл и внедрение зависимостей

`KeitaroClient` создаёт один `httpx.AsyncClient` и переиспользует его
соединения. HTTPX-клиент создаётся при старте FastAPI-приложения в
`lifespan`, сохраняется в `app.state.keitaro_client` и закрывается при
остановке приложения.

Для получения клиента в маршрутах и сервисах используется FastAPI dependency:

```python
from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_keitaro_client
from app.clients.keitaro_client import KeitaroClient
from app.clients.keitaro_schemas import KeitaroCampaign


async def list_campaigns(
    client: Annotated[KeitaroClient, Depends(get_keitaro_client)],
) -> list[KeitaroCampaign]:
    return await client.get_campaigns(limit=100)
```

Сервис должен получать клиент через конструктор или dependency, а не
создавать его самостоятельно. Это обеспечивает переиспользование соединений
и единый жизненный цикл.

## 6. Методы

### 6.1. Кампании

| Метод | HTTP-операция | Возвращает |
|---|---|---|
| `get_campaigns(*, offset=None, limit=None)` | `GET /campaigns` | `list[KeitaroCampaign]` |
| `get_campaign(campaign_id)` | `GET /campaigns/{id}` | `KeitaroCampaign` |
| `create_campaign(payload)` | `POST /campaigns` | `KeitaroCampaign` |

`update_campaign` в KTR-03 не реализован: последующие задачи KTR-04 и
KTR-05 не требуют обновления кампании через Keitaro API.

### 6.2. Потоки

| Метод | HTTP-операция | Возвращает |
|---|---|---|
| `get_campaign_streams(campaign_id)` | `GET /campaigns/{id}/streams` | `list[KeitaroStream]` |
| `get_stream(stream_id)` | `GET /streams/{id}` | `KeitaroStream` |
| `create_stream(payload)` | `POST /streams` | `KeitaroStream` |
| `update_stream(stream_id, payload)` | `PUT /streams/{id}` | `KeitaroStream` |
| `delete_stream(stream_id)` | `DELETE /streams/{id}` | `KeitaroStream` |
| `restore_stream(stream_id)` | `POST /streams/{id}/restore` | `KeitaroStream` |

`delete_stream` выполняет архивацию потока: API Keitaro не удаляет поток
физически. Восстановление выполняется `restore_stream`.

### 6.3. Справочники потоков

| Метод | HTTP-операция | Возвращает |
|---|---|---|
| `get_stream_types()` | `GET /stream_types` | `list[KeitaroStreamType]` |
| `get_stream_schemas()` | `GET /stream_schemas` | `list[KeitaroStreamSchema]` |
| `get_stream_filters()` | `GET /stream_filters` | `list[KeitaroStreamFilter]` |
| `get_streams_actions()` | `GET /streams_actions` | `list[KeitaroStreamAction]` |

Форматы ответов `stream_types` и `stream_schemas` соответствуют
live-проверке KTR-01 (`{value, name}` и `{value, name, description}`), а не
обобщённой схеме `StreamAction` из OpenAPI.

### 6.4. Offers

| Метод | HTTP-операция | Возвращает |
|---|---|---|
| `get_offers()` | `GET /offers` | `list[KeitaroOffer]` |
| `get_offer(offer_id)` | `GET /offers/{id}` | `KeitaroOffer` |

Отдельного endpoint для управления Offers внутри потока нет. Связанные
Offers находятся в поле `KeitaroStream.offers` и имеют тип
`KeitaroOfferStream` (`offer_id`, `share`, `state`). Изменение состава
Offers выполняется через `update_stream` с массивом `offers`.

Имени Offer в `KeitaroOfferStream` нет. Для обогащения названий используется
`get_offers()` (`GET /offers`): он возвращает все глобальные Offers с полем
`name` одним запросом. Фильтра по списку ID в `GET /offers` спецификация не
предоставляет; `get_offer(id)` возвращает один Offer и для массового
обогащения не используется.

Глобальный Offer и Offer внутри потока — разные сущности. Клиент не удаляет
глобальные Offers.

### 6.5. Справочники для Campaign Creator

| Метод | HTTP-операция | Возвращает |
|---|---|---|
| `get_domains()` | `GET /domains` | `list[KeitaroDomain]` |
| `get_groups(group_type="campaigns")` | `GET /groups?type=...` | `list[KeitaroGroup]` |
| `get_traffic_sources()` | `GET /traffic_sources` | `list[KeitaroTrafficSource]` |

Допустимые значения `group_type`: `campaigns`, `offers`, `landings`,
`domains`.

## 7. Модели запросов и ответов

Модели Keitaro находятся в `app/clients/keitaro_schemas.py` и имеют префикс
`Keitaro`.

- Модели ответов используют `extra="allow"`: фактические ответы Keitaro
  содержат поля, отсутствующие в OpenAPI-схеме. Дополнительные поля
  сохраняются в `model_extra`.
- Модели запросов используют `extra="forbid"`: неизвестные поля не будут
  отправлены в Keitaro.
- При сериализации запроса применяется
  `model_dump(mode="json", by_alias=True, exclude_unset=True)`. В Keitaro
  отправляются только явно заданные поля, что важно для частичного
  `PUT /streams/{id}`.
- Поле потока `schema` доступно в Python-коде как `stream_schema`, но
  сериализуется в JSON как `schema`.

Учтённые особенности Keitaro API:

- `domain_id` отсутствует в схеме ответа `Campaign`, но подтверждён
  live-проверкой и присутствует в модели.
- `Filter.payload` в спецификации описан строкой, а фактически возвращается
  массивом строк. Модель принимает оба варианта и нормализует их к списку.
- `Filter.oid` в спецификации описан строкой, но тестовый стенд 2026-11-24
  возвращает число. Модель нормализует `int` к `str`; строки и `None` не
  меняются.
- `group_id` в запросе кампании описан строкой, а в ответе — целым числом.
  Модель запроса принимает `int` или `str` и приводит значение к строке.
- `share` оффера — целое число процентов. Ограничения диапазона и суммы в
  документации не зафиксированы.

### 7.1. Примеры запросов

Создание кампании:

```http
POST /admin_api/v1/campaigns
Api-Key: <api-key>
Content-Type: application/json

{
  "name": "Adrobot Campaign",
  "alias": "adrobot-<uuid>",
  "domain_id": 1,
  "group_id": "2",
  "traffic_source_id": 3
}
```

Создание Geo Stream (структура подтверждена live-проверкой KTR-01):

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
    {"name": "country", "mode": "accept", "payload": ["AU"]}
  ]
}
```

Создание Offer Stream:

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
  "offers": [
    {"offer_id": 10, "share": 100, "state": "active"}
  ]
}
```

Обновление состава Offers (подтверждено live E2E 2026-11-24: массив заменяет состав целиком):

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

## 8. Исключения

Иерархия находится в `app/clients/keitaro_errors.py`.

| Исключение | Причина | `unknown_outcome` |
|---|---|---|
| `KeitaroError` | Базовая ошибка | `False` |
| `KeitaroConfigurationError` | Ошибка конфигурации клиента | `False` |
| `KeitaroTransportError` | Сетевая ошибка | `True` для POST/PUT/PATCH/DELETE |
| `KeitaroTimeoutError` | Таймаут запроса | `True` для POST/PUT/PATCH/DELETE |
| `KeitaroHTTPError` | Keitaro вернул не-2xx статус | `False` |
| `KeitaroResponseError` | Некорректный JSON или несоответствие схеме | `True` для изменяющих запросов |

`KeitaroHTTPError` содержит `status_code` и безопасное `error_message`.
Тексты ошибок не содержат API Key, заголовков и полных тел запросов или
ответов.

### 8.1. Неопределённый результат

Таймаут, сетевой разрыв или некорректный 2xx-ответ на изменяющий запрос не
позволяют утверждать, что операция не была выполнена в Keitaro. В этом
случае `unknown_outcome == True`.

Бизнес-сервис должен:

1. Не повторять изменяющий запрос автоматически.
2. Проверить фактическое состояние объекта через GET-запрос.
3. Повторять операцию только после подтверждённого расхождения.

Пример:

```python
from app.clients.keitaro_errors import KeitaroError

try:
    campaign = await client.create_campaign(payload)
except KeitaroError as exc:
    if exc.unknown_outcome:
        # Не повторять POST /campaigns.
        # Проверить наличие кампании через get_campaigns() по alias.
        ...
    raise
```

Автоматических повторных запросов клиент не выполняет.

## 9. Логирование

Для успешных запросов логируются:

- HTTP-метод;
- endpoint;
- HTTP-статус;
- длительность выполнения.

Для ошибок дополнительно логируется безопасное описание ошибки или тип
сетевого исключения.

Не логируются:

- `Api-Key`;
- заголовки авторизации;
- тела запросов и ответов;
- другие секреты.

## 10. Использование в сервисном слое

Клиент должен передаваться в сервис через dependency injection. Бизнес-логика
и обработка состояний публикации и синхронизации остаются в сервисах.

```python
from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_keitaro_client
from app.clients.keitaro_client import KeitaroClient
from app.clients.keitaro_schemas import KeitaroCampaignCreate


class CampaignPublishingService:
    """Пример сервиса, использующего KeitaroClient."""

    def __init__(self, keitaro_client: KeitaroClient) -> None:
        self._keitaro = keitaro_client

    async def create_remote_campaign(
        self,
        *,
        alias: str,
        name: str,
        domain_id: int,
        group_id: int,
        traffic_source_id: int,
    ):
        return await self._keitaro.create_campaign(
            KeitaroCampaignCreate(
                alias=alias,
                name=name,
                domain_id=domain_id,
                group_id=group_id,
                traffic_source_id=traffic_source_id,
            )
        )


def get_campaign_publishing_service(
    client: Annotated[KeitaroClient, Depends(get_keitaro_client)],
) -> CampaignPublishingService:
    return CampaignPublishingService(client)
```

Пример является иллюстративным: полноценная бизнес-логика публикации
реализуется в KTR-04.

## 11. Тестирование

Тесты клиента:

- `backend/tests/test_keitaro_client.py`;
- `backend/tests/test_keitaro_client_local.py`;
- `backend/tests/test_keitaro_schemas.py`.

Используется `httpx.MockTransport`. Реальные запросы к Keitaro в
автоматических тестах не выполняются.

Отдельный live E2E 2026-11-24 выполнялся против тестового стенда вручную и не
входит в автоматический набор; он подтвердил структуру ответов и семантику
`PUT /streams/{id}`.

Проверяются:

- URL, заголовок `Api-Key`, query-параметры и JSON-тело;
- разбор успешных ответов, включая вложенные `filters` и `offers`;
- HTTP-ошибки, ошибки соединения, таймауты и некорректный JSON;
- неопределённый результат изменяющих операций;
- отсутствие API Key в логах и исключениях;
- закрытие HTTP-клиента;
- нормализация базового URL и проверка конфигурации.

Запуск:

```bash
docker compose exec backend pytest -q
```

## 12. Ограничения и открытые вопросы

- Семантика `PUT /streams/{id}` для массивов `filters` и `offers` подтверждена
  live E2E 2026-11-24: переданный массив `offers` заменяет состав целиком,
  Offer, исключённый из массива, удаляется, ответ содержит полный состав.
  Клиент по-прежнему передаёт массив в том виде, в котором его сформировал
  вызывающий сервис; для изменения состава Offers применяется
  read-modify-write и полный массив.
- Ограничения `share` (диапазон, сумма, округление) не описаны
  документацией. Live E2E 2026-11-24 проверил `100`, `50/50` и `60/40`;
  произвольные дробные веса и сумма, отличная от 100, не проверялись.
  Преобразование весов Adrobot в целые проценты выполняет KTR-05.
- Идемпотентность, rate limits, таймауты и транзакционность Keitaro API не
  документированы. Клиент не выполняет автоматических повторов.
- Сохранение переданного `alias` кампании подтверждено live E2E 2026-11-24;
  уникальность при коллизии alias не проверена. Сверка после неопределённого
  `Publish` должна учитывать это ограничение.
- Права и ограничения редакции Keitaro (HTTP 402) обрабатываются как
  обычная `KeitaroHTTPError`.
- Клиент не выполняет реальных запросов к Keitaro в тестах и не содержит
  бизнес-логики публикации, Fetch, Push или Cancel.
