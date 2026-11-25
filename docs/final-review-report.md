# Итоговый отчёт финальной проверки KTR-07

Дата проверки: 2026-11-22.

Базовый коммит: `61f3e13 task KTR-06-frontend` (плюс незакоммиченные
исправления KTR-07 в рабочем дереве).

Окружение:

- Linux;
- Python 3.14, зависимости Backend из `.venv`;
- Node.js 24.22.3, npm 11.19.1;
- PostgreSQL 18 в Docker Compose;
- Docker Compose для запуска сервисов;
- Keitaro: на 2026-11-22 настроенный экземпляр был недоступен (admin HTTP 403,
  API HTTP 401); проверки интеграции выполнены на mock-тестах и
  `keitaro_client_local`.
- **Обновление 2026-11-24:** доступ к тестовому Keitaro восстановлен на новом
  стенде; выполнены live smoke и полный E2E через Backend + PostgreSQL.
  Актуальные результаты — раздел 14. Сведения ниже, относящиеся к 2026-11-22,
  сохранены как исторические.

## 1. Общий результат

Приложение соответствует согласованному объёму KTR-01–06:

- Campaign Creator создаёт кампанию, Geo Stream, Offer Stream и стартовый Offer;
- Campaign Editor работает с Offers внутри существующих потоков;
- реализованы Fetch, Push, Cancel, ADD, REMOVE, BRING BACK, Pin/Unpin;
- Frontend взаимодействует только с Backend API;
- локальные данные сохраняются при ошибках внешней системы;
- миграции применяются на чистой БД;
- тесты Backend и Frontend проходят.

Подтверждённых Critical-дефектов не найдено. Подтверждённых High-дефектов
кода не найдено. Основной High-риск — невозможность live-проверки реального
Keitaro; он вынесен в разделы 8 и 10.

Исправлены обнаруженные Low/Medium-дефекты документации, UI и тестов
(раздел 9). Требования, API-контракты, схема БД и архитектура не изменялись.

## 2. Проверенные компоненты

- Backend FastAPI: маршруты, сервисы, схемы, исключения.
- SQLAlchemy-модели и Alembic-миграции.
- PostgreSQL: структура, ограничения, уникальность, каскады.
- Keitaro Client: HTTPX, конфигурация, ошибки, логирование, отсутствие повторов.
- Локальный клиент Keitaro: in-memory имитация для проверки Frontend.
- Campaign Creator и Campaign Publishing Service.
- Campaign Editor: StreamSyncService, StreamEditorService, StreamPushService,
  OfferWeightService.
- Frontend Vue 3 + TypeScript: маршрутизация, API-клиент, страницы, компоненты,
  состояния, ошибки, адаптивность.
- Docker Compose: postgres, backend, frontend.
- Тестовая инфраструктура Backend и Frontend.
- Документация: README, architecture, clarifications, спецификация, задачи.

## 3. Результаты запуска Backend и Frontend

### Backend

- Приложение запускается через Uvicorn.
- Проверен запуск с `KEITARO_CLIENT=keitaro_client_local` без реального Keitaro.
- Health-check `/health` возвращает успешный статус при доступной БД.
- `GET /api/campaigns` через Frontend proxy возвращает список кампаний.
- Миграции применяются командой `alembic upgrade head`.

### Frontend

- `npm run type-check` — успешно.
- `npm run build` — успешно; Vite собрал production-бандл.
- Dev-сервер Vite и production-образ nginx обслуживают SPA.
- Проверены desktop- и mobile-ширины (1440 px и 390 px):
  - список кампаний, модальное создание, карточка кампании;
  - Offer Stream сверху, Geo Stream снизу;
  - pending-раздел, кнопки `PUSH TO KT` / `CANCEL`, `ADD`, `REMOVE`,
    `BRING BACK`, Pin;
  - таблицы на узком экране используют горизонтальную прокрутку.
- Ошибка загрузки списка и карточки теперь показывает кнопку «Повторить».

## 4. Результаты проверки миграций

На чистой временной базе выполнено `alembic upgrade head`.

- Текущая ревизия: `0005_stream_editor_state (head)`.
- История миграций: `0001_initial → 0002_campaigns → 0003_remove_campaign_geo_offer
  → 0004_streams_offers → 0005_stream_editor_state`.
- Созданы таблицы: `alembic_version`, `campaigns`, `streams`, `streams_offers`.
- Проверены первичные и внешние ключи:
  - `streams.campaign_id → campaigns.id ON DELETE CASCADE`;
  - `streams_offers.stream_id → streams.id ON DELETE CASCADE`.
- Проверены ограничения:
  - `uq_campaigns_alias`, `uq_campaigns_keitaro_campaign_id`;
  - `uq_streams_campaign_keitaro`, `uq_streams_campaign_geo`;
  - `uq_streams_offers_stream_offer`, `uq_streams_offers_keitaro_id`;
  - проверки `kind`, `schema`, `keitaro_type`, `sync_status`;
  - проверки диапазона весов `0..100`, `synced_weight`, `previous_weight`;
  - проверка GEO-кода `^[A-Z]{2}$` и правила `geo_code` только для Geo Stream.
- Уникальность GEO проверена:
  - дубликат `(campaign_id, geo_code)` внутри кампании отклоняется;
  - одинаковый GEO в разных кампаниях разрешён (добавлен тест).
- Миграции не требуют ручного изменения схемы.
- Структура `campaigns → streams → streams_offers` соответствует архитектуре.

## 5. Результаты тестирования

### Backend

Команда: `pytest -q`.

Результат: **178 passed** (12.02 с), 0 failed, 0 skipped при заданном
`TEST_DATABASE_URL`.

Покрыты:

- Campaign Creator: создание, валидация, уникальность alias, auto-publish,
  повторный Publish, частичный успех, ошибки и unknown;
- конкурентная публикация;
- reconcile после неопределённого результата;
- Fetch: обновление, восстановление потоков, частичный успех, отсутствие
  дубликатов, сохранение pending-изменений, ошибки;
- ADD / REMOVE / BRING BACK / Pin / Unpin;
- Cancel и снимки состояния;
- Push: добавление, удаление, веса, конфликты, partial, timeout, unknown,
  повторная попытка после проверки;
- веса: округление, закреплённые веса, сумма 100%, граничные случаи;
- Keitaro Client: URL, API Key, HTTPX, ошибки, таймауты, некорректный JSON,
  отсутствие секретов в логах, отсутствие автоматических повторов;
- локальный клиент Keitaro;
- миграции и схема БД.

Линтер:

- `ruff check app tests` — **All checks passed**;
- `ruff format --check app tests` — **61 files already formatted**.

### Frontend

Команда: `npm test`.

Результат: **37 passed** (5 test files), 0 failed.

Покрыты:

- список кампаний, empty/loading/error, retry, переход по «Редактировать»;
- создание кампании в модальном окне, валидация, поиск Offer, ручной ID,
  ошибка API, переход к созданной кампании;
- карточка: порядок Offer Stream / Geo Stream, Geo read-only;
- ADD вручную и через поиск, сохранение имени Offer;
- REMOVE и BRING BACK;
- Pin/Unpin;
- Fetch: успех, предупреждения, ошибка с сохранением данных, retry загрузки;
- Push: success и partial с ошибками;
- Cancel;
- видимость и доступность Publish для всех статусов;
- блокировка повторных операций;
- форматирование весов и фильтров;
- обработка ошибок API, включая 422 и сетевую ошибку.

Проверки:

- `npm run type-check` — успешно;
- `npm run build` — успешно.

### Тестовая изоляция

- Backend-тесты не используют реальный Keitaro.
- Для Keitaro используются mock-клиент и локальный in-memory клиент.
- Тесты БД используют отдельную `TEST_DATABASE_URL`; конфигурация запрещает
  совпадение с рабочей БД.
- Frontend-тесты используют mock API-модулей и не требуют Backend/Keitaro.

## 6. Результаты проверки основных пользовательских сценариев

Сквозной сценарий на `keitaro_client_local`: **29/29 проверок пройдено**.

Проверено:

- создание кампании в состоянии `draft`;
- создание двух стартовых потоков;
- наличие кампании в `GET /campaigns`;
- Publish → `published`, сохранение `keitaro_campaign_id`;
- Fetch → потоки и Offers `synced`;
- ADD → локальный `pending_create`, равное распределение весов;
- Pin → вес не меняется;
- ADD третьего Offer → закреплённый вес сохраняется, остаток делится между
  незакреплёнными;
- REMOVE опубликованного Offer → архив, вес `0`, `pending_delete`, Pin снят;
- BRING BACK → Offer активен, вес пересчитан Backend;
- REMOVE неопубликованного Offer → физическое удаление локальной записи;
- повторный ADD → `pending_create`;
- Push → `success`, все Offers `synced`, сохранены `keitaro_offer_stream_id`;
- сумма весов после Push = 100%;
- Unpin → Offer участвует в перераспределении;
- ADD после Push → pending;
- локальное удаление синхронизированного Offer → `pending_delete`;
- Cancel → удалён новый unpublished Offer, восстановлен удалённый Offer,
  восстановлены веса и снят pending;
- Cancel не выполняет запросы в Keitaro.

Дополнительно проверены unit/integration-тестами:

- ошибки Keitaro не удаляют локальные данные;
- timeout/unknown не приводят к слепому повтору;
- повторный Push не дублирует подтверждённые операции;
- Fetch при ошибке не архивирует Offers;
- параллельный Publish создаёт кампанию один раз;
- сохранность данных после перезапуска Backend в Compose.

## 7. Результаты проверки интеграции с Keitaro

**Обновление 2026-11-24:** доступ восстановлен, live-проверка выполнена; см.
раздел 14. Пункты ниже описывают состояние на 2026-11-22 и сохранены как
исторические.

- Реальный экземпляр Keitaro недоступен:
  - `https://tlgk.host/admin/` возвращает HTTP 403;
  - настроенный API Key возвращает HTTP 401 `Invalid API key`.
- Изменяющие live-запросы к Keitaro не выполнялись.
- Проверки выполнены на:
  - `httpx.MockTransport` для `KeitaroClient`;
  - тестовом двойнике Keitaro в Backend-тестах;
  - `keitaro_client_local` для ручных сквозных сценариев.
- Подтверждено тестами:
  - передача `Api-Key` и query-параметров;
  - корректное построение URL и базового пути `/admin_api/v1`;
  - обработка HTTP-ошибок, таймаутов, сетевых ошибок и некорректного JSON;
  - различение подтверждённой ошибки и неопределённого результата;
  - отсутствие автоматических повторов изменяющих запросов;
  - отсутствие API Key в логах и исключениях;
  - закрытие HTTP-клиента.
- Семантика `PUT /streams/{id}` при удалении Offer через исключение из массива
  `offers` остаётся неподтверждённой live-проверкой. Backend использует
  read-modify-write и полный массив активных Offers; Frontend отображает
  результат, полученный от Backend.
  **Актуализировано 2026-11-24:** `PUT /streams/{id}` с массивом `offers`
  заменяет состав целиком; Offer, исключённый из массива, удаляется; ответ
  содержит полный состав. Подтверждено live E2E (раздел 14).

## 8. Найденные проблемы

| ID | Критичность | Компонент | Проблема | Причина | Решение |
|---|---|---|---|---|---|
| F-01 | Low | README | Утверждалось, что создание кампании не реализовано | Устаревшая формулировка после изменения объёма | Исправлено |
| F-02 | Low | KTR-07 | Проверки `Save`, сохранения кампании и изменения параметров потоков | Устаревший объём | Исправлено |
| F-03 | Low | architecture.md | `Save` описан как реализуемая операция; дублирующая заметка | Устаревший объём | Исправлено |
| F-04 | Medium | Frontend | При ошибке загрузки списка и карточки не было кнопки «Повторить» | Недоработка UI относительно спецификации | Исправлено |
| F-05 | Low | Backend tests | Не было отдельного теста, что одинаковый GEO разрешён в разных кампаниях | Неполное покрытие ограничения | Тест добавлен |
| F-06 | Low | Frontend tests | Не покрывались переход к созданной кампании и ADD через поиск Offer | Неполное покрытие UI-сценариев | Тесты добавлены |
| F-07 | Low | architecture.md | В структуре проекта отсутствовали локальный клиент, протокол и каталоги Frontend | Документация отставала от реализации | Исправлено |
| F-08 | Low | README | Не было указано, что часть документации исключена из Git | Отсутствовало пояснение | Исправлено |

## 9. Исправленные проблемы

- F-01 — README исправлен: создание кампании реализовано, редактирование
  кампании и `Save` — нет.
- F-02 — KTR-07 приведён к согласованному объёму.
- F-03 — architecture.md очищен от `Save` и дублирующих формулировок.
- F-04 — добавлены кнопки «Повторить» при ошибке загрузки списка и карточки;
  добавлены тесты.
- F-05 — добавлен тест `test_geo_stream_same_geo_allowed_across_campaigns`.
- F-06 — добавлены тесты перехода к созданной кампании и ADD через поиск Offer.
- F-07 — обновлена структура проекта в architecture.md.
- F-08 — README дополнен пояснением об исключённых из Git материалах.

После исправлений повторно выполнены Backend- и Frontend-проверки; результаты
указаны в разделе 5.

## 10. Неисправленные проблемы и причины

Статусы U-01 и U-02 обновлены 2026-11-24: обе проблемы закрыты live-проверкой
(раздел 14); формулировки проблем сохранены историческими.

| ID | Критичность | Проблема | Причина | Статус |
|---|---|---|---|---|
| U-01 | High (риск проверки) | Реальная интеграция с Keitaro не проверена live | HTTP 403 admin, HTTP 401 API Key; доступ отсутствовал на 2026-11-22 | Закрыто 2026-11-24: live smoke и полный E2E на тестовом стенде выполнены (раздел 14) |
| U-02 | High (риск проверки) | Семантика удаления Offer через `PUT /streams/{id}` не подтверждена | Нет доступа к реальному Keitaro на 2026-11-22 | Закрыто 2026-11-24: `offers` заменяет состав целиком, удаление подтверждено (раздел 14) |
| U-03 | Medium (ограничение проверки) | Пересборка backend-образа Docker в текущем окружении зависла на установке build-зависимостей pip | Сетевое/окруженческое ограничение установки зависимостей | Compose runtime проверен с bind-mount текущего кода; пересборка образа не подтверждена |
| U-04 | Low | `CLAUDE.md`, `docs/keitaro-api.yaml`, `docs/references/` отсутствуют в Git | Исключены через `.gitignore` как предоставляемые материалы | Документировано в README |
| U-05 | Low | У Offers, полученных через Fetch, может отображаться только `[id]` | Backend не заполняет `streams_offers.name` при Fetch | Ограничение данных; для добавленных через UI Offers имя передаётся |
| U-06 | Low | Badge потока «Синхронизировано» отображается одновременно с pending Offers | Статус потока и статусы Offers различаются | Технически корректно; UX можно уточнить |
| U-07 | Low | Веса в UI округляются до 2 знаков; сумма отображения может быть 99.99% | Точные значения Backend — до 4 знаков | Полное значение доступно в tooltip; бизнес-логика не меняется |
| U-08 | Low | 5 moderate уязвимостей в dev-зависимостях npm | Транзитивные dev-зависимости | Production-зависимости: 0 уязвимостей |
| U-09 | Low | Локальный Keitaro хранит данные в памяти | Имитатор предназначен для разработки | Состояние сбрасывается при перезапуске Backend |
| U-10 | Low | Список кампаний без пагинации | В текущем объёме не требуется | При росте данных потребуется пагинация |

Critical-проблем не обнаружено.

## 11. Известные ограничения

- На 2026-11-22 реальный Keitaro был недоступен; **обновлено 2026-11-24:**
  live-сценарии Publish/Fetch/Push/Cancel/ADD/REMOVE/BRING BACK проверены на
  тестовом стенде (раздел 14).
- **Обновлено 2026-11-24:** `PUT /streams/{id}` и удаление Offer через массив
  `offers` подтверждены live E2E (раздел 14).
- `CAMPAIGN_AUTO_PUBLISH=true` проверен автоматическими тестами с mock Keitaro.
- Редактирование кампании, `Save` и CRUD потоков не входят в согласованный
  объём.
- `VIEW IN KT` и `SHOW ALL OFFERS` не реализованы: Backend не предоставляет
  необходимые данные/URL.
- Часть документации и референсов не входит в Git; чистое клонирование не
  содержит `CLAUDE.md`, `docs/keitaro-api.yaml`, `docs/references/`.
- Backend-образ Docker в текущем окружении не пересобран из-за зависания
  установки build-зависимостей pip; runtime Compose проверен с bind-mount
  текущего кода.
- Локальный клиент Keitaro — только development-инструмент; по умолчанию
  используется реальный `keitaro_client`.
- Миграции применяются отдельной командой `alembic upgrade head`;
  автоматическое создание схемы при старте приложения намеренно не
  используется.
- Домен, группа и источник трафика вводятся числовыми ID: Backend не
  предоставляет справочники этих сущностей.

## 12. Итоговая оценка готовности

- Критические дефекты: **0**.
- Подтверждённые High-дефекты кода: **0**.
- Medium-дефект UI (отсутствие retry) исправлен.
- Low-дефекты документации, тестов и UI исправлены или задокументированы.

Приложение готово к использованию в согласованном объёме (Campaign Creator и
Campaign Editor с CRUD Offers). 2026-11-24 на тестовом стенде Keitaro
выполнены live smoke и полный E2E через Backend + PostgreSQL: Publish, Fetch,
Push, ADD, REMOVE, BRING BACK и Cancel подтверждены (раздел 14). Остаются
непроверенными UI-сценарий в браузере, live-обработка частичных
ошибок/таймаутов, `state=disabled`, большие кампании и
`CAMPAIGN_AUTO_PUBLISH=true`; они перечислены в разделе 14.5.

## 13. Сверка по задачам KTR-01–07

### 13.1. Задачи

| Задача | Ключевые требования | Доказательства | Статус |
|---|---|---|---|
| KTR-01 | Исследование Keitaro API, ограничений, сценариев Publish/Fetch/Push/Cancel, рекомендации | `docs/keitaro-api-analysis.md`: авторизация, кампании, потоки, Offers, справочники, ошибки, сценарии, открытые вопросы, матрица соответствия | Выполнено |
| KTR-02 | Структура проекта, Docker Compose, PostgreSQL, Alembic, health, конфигурация, тесты, README | `docker-compose.yml`, `backend/`, `frontend/`, миграции `0001–0005`, `/health`, `.env.example`, README | Выполнено; пересборка backend-образа в текущем окружении не завершена (раздел 10) |
| KTR-03 | `KeitaroClient` на HTTPX, Api-Key, конфигурация, ошибки, таймауты, типизация, логирование, mock-тесты | `backend/app/clients/keitaro_client.py`, `keitaro_schemas.py`, `keitaro_errors.py`, `docs/keitaro-client.md`, `tests/test_keitaro_client.py` | Выполнено |
| KTR-04 | Таблицы и модели, локальное создание кампании, Publish, reconcile, auto-publish, частичный успех, конкурентность, API, тесты, README | `models/`, миграции `0002–0004`, `campaign_service.py`, `campaign_publishing_service.py`, `campaign_creator_service.py`, `tests/test_campaign_*.py`, README | Выполнено |
| KTR-05 | Fetch, ADD/REMOVE/BRING BACK, Pin/Unpin, Push, Cancel, веса, конфликты, частичный успех, unknown, тесты | `stream_*_service.py`, `offer_weight_service.py`, `tests/test_stream_*.py`, `tests/test_offer_weights.py`, architecture, README | Выполнено; live-семантика `PUT /streams/{id}` подтверждена 2026-11-24 (раздел 14) |
| KTR-06 | Vue 3 + TypeScript, список и модальное создание кампаний, карточка, Offer/Geo Stream, Offers CRUD, Publish/Fetch/Push/Cancel, API-клиент, тесты, README | `frontend/src/**`, `frontend/tests/**`, `docs/campaign-editor-specification.md`, README | Выполнено |
| KTR-07 | Финальная проверка, исправление допустимых дефектов, отчёт | Настоящий отчёт; исправления F-01–F-08; повторные проверки | Выполнено |

### 13.2. Исходное ТЗ и уточнения

| Требование | Статус | Примечание |
|---|---|---|
| Создаватор: название, GEO, ID Offer, домен, группа, источник; два потока | Выполнено | `POST /campaigns`, поля `domain_id`, `group_id`, `traffic_source_id`; Geo Stream → Google, Offer Stream → Offer |
| Редактор: добавление/удаление Offers существующей кампании | Выполнено | ADD/REMOVE/BRING BACK, веса, Push/Cancel |
| Local-first: локальные изменения без автоматической отправки | Выполнено | Запросы к Keitaro только по Publish/Fetch/Push |
| Publish, Fetch, Push, Cancel | Выполнено | Реализованы, покрыты тестами и проверены live E2E 2026-11-24 (раздел 14) |
| Разделение локального и синхронизированного состояния | Выполнено | `sync_status`, снимки `synced_*`, computed-флаги |
| Уникальность GEO в рамках кампании | Выполнено | `uq_streams_campaign_geo`, тесты внутри кампании и между кампаниями |
| Автоматическое распределение весов и Pin | Выполнено | Backend пересчитывает при изменении состава Offers; закреплённые веса сохраняются. REMOVE снимает Pin и ставит 0%, BRING BACK возвращает Offer без Pin и пересчитывает веса |
| Сохранность локальных данных при ошибках | Выполнено | Тесты Fetch/Push/Cancel, partial/unknown; UI не сбрасывает данные |
| Повторные операции без дубликатов | Выполнено | Тесты повторного Fetch/Publish/Push |
| README с запуском и миграциями | Выполнено | Docker Compose, `.env`, Alembic, тесты |
| Редактирование кампании / `Save` | Не реализовано по решению 2026-11-22 | Зафиксировано в README, architecture, clarifications |
| Создание/редактирование/удаление потоков | Не реализовано по решению 2026-11-22 | Только два стартовых потока в KTR-04; Fetch может импортировать/восстановить потоки |
| Live-проверка реального Keitaro | Выполнена 2026-11-24 | Live smoke и полный E2E на тестовом стенде (раздел 14) |

### 13.3. Чек-лист live-проверки на реальном Keitaro

1. Подтвердить доступ к admin и API Key; выполнить `GET /campaigns`.
2. Создать кампанию и опубликовать; проверить кампанию и два потока в Keitaro.
3. Повторно вызвать Publish; убедиться в отсутствии дубликатов.
4. Выполнить Fetch; проверить полноту потоков и Offers для кампании.
5. Проверить маппинг `keitaro_stream_id`, `keitaro_offer_stream_id`, весов.
6. Добавить Offer, изменить веса, удалить Offer, выполнить Push; проверить
   фактический результат в Keitaro.
7. Подтвердить семантику `PUT /streams/{id}`: удаляется ли Offer, исключённый
   из массива `offers`, и сохраняются ли переданные `share`.
8. Проверить поведение `state = disabled` и отличие от отсутствия Offer.
9. Удалить Offer напрямую в Keitaro, выполнить Fetch; проверить `removed`,
   архив и BRING BACK; затем Push.
10. Проверить частичную ошибку/таймаут и отсутствие слепого повторного POST.
11. Проверить большие кампании: полноту `GET /campaigns/{id}/streams`.
12. При включённом `CAMPAIGN_AUTO_PUBLISH=true` проверить автопубликацию и
    отображение ошибок/неизвестного результата.

## 14. Обновление 2026-11-24: live smoke и полный E2E

### 14.1. Доступ и стенд

- 2026-11-24 доступ к тестовому Keitaro восстановлен на новом стенде:
  `https://keitaro-for-tests.etolegko.com/admin_api/v1`; авторизация —
  заголовок `Api-Key`.
- Read-only проверки: 170 Offers (18001–18170), домен 1813, группа кампаний
  10332, источник 836; кампаний у ключа не было.
- `httpx` и `curl` получают HTTP 200; Python `urllib` блокируется Cloudflare
  Error 1010, поэтому live-проверки выполнялись через `httpx`/`curl`.
- Стенд реализует подмножество Admin API: отсутствуют `/stream_types`,
  `/stream_schemas`, `/stream_filters`, `/streams_actions`; Offers, домены,
  группы и источники доступны только для чтения; `DELETE /streams/{id}` и
  `DELETE /campaigns/{id}` удаляют объекты физически, архива и restore нет.
  Adrobot эти операции не использует.

### 14.2. Исправленный дефект

Стенд возвращает `filters[].oid` числом, тогда как спецификация описывает его
строкой. Модель `KeitaroFilter.oid: str | None` отклоняла такой ответ:

```text
filters.0.oid
  Input should be a valid string [type=string_type, input_value=56, input_type=int]
```

Последствия:

- `POST /streams` Geo Stream фактически создавал поток, но клиент не мог
  разобрать ответ. `KeitaroResponseError` для POST имеет
  `unknown_outcome=True`, поэтому Publish мог перевести кампанию в
  `publication_unknown`, хотя поток уже создан.
- `GET /campaigns/{id}/streams` не проходил валидацию для любого потока с
  фильтром страны, что ломало Fetch и reconcile.

Исправление: в `KeitaroFilter` добавлен before-validator, приводящий `int` к
`str`; строки и `None` не меняются. Добавлены регрессионные тесты в
`backend/tests/test_keitaro_schemas.py` и
`backend/tests/test_keitaro_client.py`. После исправления клиентский
smoke-тест повторён: Geo Stream, список потоков и PUT проходят валидацию.

### 14.3. Полный E2E через Backend API и PostgreSQL

Окружение: отдельная БД `adrobot_e2e`, миграции `0001–0005`, временный
Backend на свободном порту, `KEITARO_CLIENT=keitaro_client`,
`CAMPAIGN_AUTO_PUBLISH=false`. Рабочая БД `adrobot` не использовалась.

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

### 14.4. Проверки и очистка

- `pytest -q` с `TEST_DATABASE_URL` на PostgreSQL: **182 passed**.
- `ruff check .`: все проверки пройдены.
- Лог временного Backend: ошибок, предупреждений и traceback нет.
- Remote-кампания удалена (`DELETE` → 200, `GET` → 404), кампаний на стенде 0.
- Временные БД `adrobot_e2e` и `adrobot_test` удалены; PostgreSQL и временный
  Backend остановлены.

### 14.5. Что осталось непроверенным

- UI-сценарий в браузере: E2E выполнялся через Backend API, Frontend не
  управлялся браузером.
- Live-обработка частичных ошибок, таймаутов и `unknown_outcome`.
- Поведение `state=disabled` и его отличие от отсутствия Offer в массиве.
- Большие кампании и полнота `GET /campaigns/{id}/streams` при большом числе
  потоков.
- `CAMPAIGN_AUTO_PUBLISH=true` live.
- Уникальность `alias` при коллизии и автоматическое создание потоков реальным
  Keitaro.
- Ветка Fetch с восстановлением отсутствующего потока.
- В `.env` по-прежнему `KEITARO_CLIENT=keitaro_client_local`; E2E использовал
  переменные окружения. Для работы приложения против стенда нужно переключить
  на `keitaro_client` и пересоздать backend-контейнер.

### 14.6. Сопоставление с чек-листом §13.3

| № | Пункт | Статус 2026-11-24 |
|---|---|---|
| 1 | Доступ к admin и API Key, `GET /campaigns` | Выполнено |
| 2 | Создание кампании и Publish, проверка кампании и двух потоков | Выполнено |
| 3 | Повторный Publish без дубликатов | Live не проверялось; покрыто mock-тестами |
| 4 | Fetch и полнота потоков/Offers | Выполнено |
| 5 | Маппинг `keitaro_stream_id`, `keitaro_offer_stream_id`, весов | Выполнено |
| 6 | ADD, изменение весов, REMOVE, Push | Выполнено |
| 7 | Семантика `PUT /streams/{id}` | Выполнено: замена состава целиком |
| 8 | `state=disabled` против отсутствия Offer | Не проверялось |
| 9 | Удаление Offer в Keitaro, Fetch, `removed`, BRING BACK, Push | Выполнено |
| 10 | Частичная ошибка/таймаут, отсутствие слепого повтора | Live не проверялось; покрыто mock-тестами |
| 11 | Большие кампании | Не проверялось |
| 12 | `CAMPAIGN_AUTO_PUBLISH=true` live | Не проверялось |
