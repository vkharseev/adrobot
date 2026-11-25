# Adrobot

Adrobot — самостоятельное приложение для создания и управления рекламными кампаниями в Keitaro.

Приложение хранит собственные данные в PostgreSQL, а взаимодействие с Keitaro выполняет только Backend по явным действиям пользователя.

## Текущий этап

Реализованы технический каркас (KTR-02), `KeitaroClient` (KTR-03), Campaign Creator (KTR-04), Backend Campaign Editor (KTR-05), Frontend (KTR-06) и финальная проверка (KTR-07):

- Backend на FastAPI.
- Frontend на Vue 3 + TypeScript + Vite: список кампаний, создание в модальном окне, карточка с Offer Stream и Geo Stream, управление Offers, Publish, Fetch, Push и Cancel.
- PostgreSQL.
- Docker Compose для запуска трёх сервисов.
- Alembic для миграций.
- `KeitaroClient` на HTTPX с тестами на mock HTTP.
- Campaign Creator: локальное создание кампании, Geo Stream, Offer Stream и
  Offer, публикация стартового набора в Keitaro, частичный успех, reconcile и
  опциональная автопубликация.
- Pytest и Ruff для тестов и проверки качества кода.

Campaign Editor работает с существующими стартовыми потоками: Fetch, локальное
добавление/удаление/восстановление Offers, управление весами, Push и Cancel.
Создание и редактирование самих потоков в KTR-05 не входят в объём: при
создании кампании создаются два стартовых потока (KTR-04), далее выполняются
только операции с Offers внутри существующих потоков.

## Стек

| Компонент | Технология |
|---|---|
| Backend | Python 3.14, FastAPI, SQLAlchemy 2, Pydantic, Alembic |
| HTTP-клиент для Keitaro | HTTPX (`KeitaroClient`, KTR-03) |
| База данных | PostgreSQL 18 |
| Frontend | Vue 3, TypeScript, Vite, Vue Router |
| Контейнеризация | Docker, Docker Compose |
| Тесты и качество | Pytest, Ruff |

## Структура проекта

```text
adrobot/
├── backend/
│   ├── app/
│   │   ├── api/          # HTTP-маршруты и зависимости
│   │   ├── clients/      # KeitaroClient и внешние модели Keitaro
│   │   ├── core/         # конфигурация, БД, логирование
│   │   ├── models/       # SQLAlchemy-модели кампаний, потоков и офферов
│   │   ├── schemas/      # Pydantic-схемы API
│   │   ├── services/     # бизнес-сервисы Campaign Creator
│   │   └── main.py
│   ├── alembic/          # миграции
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── api/          # централизованный клиент и типы Backend API
│   │   ├── components/   # UI-компоненты
│   │   ├── router/
│   │   ├── styles/
│   │   ├── utils/
│   │   └── views/
│   ├── tests/            # Vitest + Vue Test Utils
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docs/                 # требования, архитектура, задачи, анализ Keitaro API
├── Makefile              # развёртывание, запуск, остановка, миграции
├── docker-compose.yml
├── .env.example
└── README.md
```

## Требования

Для запуска через Docker:

- Docker Engine.
- Docker Compose v2+ с поддержкой `--wait`.
- GNU Make.

Для локальной разработки вне Docker:

- Python 3.14+.
- Node.js 24+ и npm.
- PostgreSQL 18 (можно поднять только контейнер `postgres`).

## Развёртывание

1. Подготовьте `.env`:

   ```bash
   # выполнять только если .env ещё нет
   cp .env.example .env
   ```

   Если `.env` уже существует, не перезаписывайте его. Добавьте недостающие переменные из `.env.example`.

2. Укажите безопасные значения:

   - `POSTGRES_PASSWORD` — пароль PostgreSQL;
   - `KEITARO_CLIENT` — `keitaro_client` для реального API или `keitaro_client_local` для in-memory имитатора;
   - `KEITARO_BASE_URL` и `KEITARO_API_KEY` — адрес и ключ Keitaro;
   - при необходимости измените порты.

3. Разверните проект:

   ```bash
   make deploy
   ```

   `make deploy` собирает Docker-образы, поднимает PostgreSQL, применяет миграции,
   запускает Backend и Frontend и дожидается статуса `healthy`.

4. Откройте:

   - Frontend: <http://localhost:3000>
   - Backend health: <http://localhost:8001/health>
   - Swagger UI: <http://localhost:8001/docs>
   - Проверка через Frontend proxy: <http://localhost:3000/api/health>

Порты по умолчанию:

| Сервис | Порт на хосте | Внутренний порт |
|---|---:|---:|
| Frontend | 3000 | 80 |
| Backend | 8001 | 8000 |
| PostgreSQL | 5433 | 5432 |

Порты 8000 и 5432 не используются на хосте по умолчанию, чтобы не конфликтовать с локальными сервисами. Их можно изменить в `.env`.

## Управление приложением через make

### Что нужно

- **GNU Make** в системе. Проверка: `make --version`.
- **Docker Engine** и **Docker Compose v2+** с поддержкой `--wait`.
- Пользователь должен иметь доступ к Docker (обычно входит в группу `docker`).
- Файл **`.env`** в корне проекта. Для первого запуска:

  ```bash
  cp .env.example .env
  # заполните POSTGRES_PASSWORD, KEITARO_* и при необходимости порты
  ```

- Команды выполняются **из корня проекта** — там, где лежит `Makefile`:

  ```bash
  cd /home/vladimir/projects/freelance/adrobot
  ```

### Как вызывать

```bash
make <команда>
```

`make` без аргументов и `make help` показывают список команд. Команды с параметром
принимают его через переменную, например:

```bash
make migration m="добавить поле в streams_offers"
```

### Краткая справка по командам

| Команда | Что делает | Когда использовать и примечания |
|---|---|---|
| `make help` | Показывает список публичных команд с описанием. | Также работает просто `make`. |
| `make deploy` | Собирает образы, поднимает PostgreSQL, применяет миграции, запускает все сервисы и ждёт `healthy`. | Первый запуск и обновление после изменений кода. Требует `.env`. По сути: `build` → `migrate` → `up`. |
| `make build` | Собирает Docker-образы Backend и Frontend. | После изменений Dockerfile, зависимостей или кода. Контейнеры не перезапускает. |
| `make up` | Запускает все сервисы (`docker compose up -d --wait`). | Обычный запуск после `stop` или `down`. Образы не пересобирает. |
| `make stop` | Останавливает контейнеры. | Данные PostgreSQL сохраняются; `make up` запустит сервисы снова. |
| `make restart` | Пересоздаёт контейнеры с `--force-recreate` и ждёт `healthy`. | **После изменения `.env`.** Образы не пересобираются. |
| `make rebuild` | Пересобирает образы, применяет миграции и пересоздаёт контейнеры. | **После изменения кода или зависимостей.** Может занять несколько минут. |
| `make down` | Удаляет контейнеры (`docker compose down`). | Volume `adrobot_postgres_data` сохраняется. |
| `make down-clear` | Удаляет контейнеры **и** volume с БД (`down -v`). | **Все данные PostgreSQL будут удалены.** Используйте только осознанно. |
| `make migrate` | Применяет миграции Alembic (`alembic upgrade head`). | Поднимает PostgreSQL и запускает одноразовый backend-контейнер. Файлы миграций берутся с хоста через bind-mount `backend/alembic`. |
| `make migrate-status` | Показывает текущую ревизию Alembic. | Диагностика схемы БД. Также поднимает PostgreSQL. |
| `make migration m="..."` | Создаёт пустой файл миграции в `backend/alembic/versions` на хосте. | После создания отредактируйте файл и выполните `make migrate`. Параметр `m` обязателен. |
| `make logs` | Показывает логи всех сервисов в реальном времени. | Выход — `Ctrl+C`. |
| `make status` | Показывает статус контейнеров, порты и health. | Эквивалент `docker compose ps`. |

Служебные цели `env-check` (проверка наличия `.env`) и `db-up` (запуск только
PostgreSQL) вызываются автоматически другими командами; в справке `make help`
они не отображаются.

### Типовые сценарии

```bash
# Первое развёртывание
cp .env.example .env
# заполнить .env
make deploy

# Изменили .env (KEITARO_CLIENT, URL, ключ, порты)
make restart

# Изменили код или зависимости
make rebuild

# Остановить и снова запустить
make stop
make up

# Проверить состояние
make status

# Новая миграция
make migration m="добавить новое поле"
# отредактировать backend/alembic/versions/000X_....py
make migrate
```

### Важные замечания

- `docker compose restart` **не перечитывает `.env`** — используйте `make restart`.
- `make restart` не пересобирает образы — для изменений кода нужен `make rebuild`.
- `make migrate` применяет миграции без пересборки backend-образа, потому что
  каталог `backend/alembic` монтируется в контейнер с хоста.
- `make down` не удаляет volume с БД; `make down-clear` удаляет его необратимо.
- Если `make` не установлен в Ubuntu/Debian: `sudo apt install make`.

## Миграции

Команды `make migrate`, `make migrate-status` и `make migration m="..."` описаны
в разделе [«Управление приложением через make»](#управление-приложением-через-make).

Рабочий процесс:

1. Создать файл миграции:

   ```bash
   make migration m="описание изменения"
   ```

2. Отредактировать созданный файл в `backend/alembic/versions/`.
3. Применить миграции:

   ```bash
   make migrate
   ```

4. Если менялись модели или код приложения — пересобрать и перезапустить:

   ```bash
   make rebuild
   ```

Каталог `backend/alembic` монтируется с хоста в одноразовый backend-контейнер,
поэтому новые файлы миграций не требуют пересборки образа для `make migrate`.

Текущие миграции:

- `0001_initial` — начальная пустая миграция;
- `0002_campaigns` — таблица кампаний;
- `0003_remove_campaign_geo_offer` — удаление `geo_code` и `keitaro_offer_id`
  из таблицы кампаний;
- `0004_streams_offers` — таблицы потоков и связей офферов;
- `0005_stream_editor_state` — снимки последнего синхронизированного
  состояния Offers;
- `0006_offer_previous_pin` — сохранение Pin при удалении Offer для
  восстановления через `BRING BACK`.

## Тесты и проверки

Backend:

```bash
docker compose exec backend pytest
docker compose exec backend ruff check .
docker compose exec backend ruff format --check .
```

Тесты `KeitaroClient`, Campaign Creator и Campaign Editor используют mock Keitaro
и не требуют доступа к реальному Keitaro.

Для тестов БД используется отдельная база `adrobot_test` (переменная
`POSTGRES_TEST_DB`). В Docker Compose `TEST_DATABASE_URL` собирается
автоматически с хостом `postgres`. Тестовая инфраструктура создаёт базу и
таблицы, а также отказывается работать, если `TEST_DATABASE_URL` указывает на
рабочую базу `DATABASE_URL`. Пользователь PostgreSQL должен иметь право
`CREATE DATABASE` (в стандартном Docker Compose это так).

Запуск только интеграционных тестов:

```bash
docker compose exec backend pytest -m integration
```

При локальном запуске без `TEST_DATABASE_URL` тесты, требующие PostgreSQL,
пропускаются.

Frontend:

```bash
cd frontend
npm ci
npm run type-check
npm run build
npm test
```

Frontend-тесты используют mock API и не требуют Backend или Keitaro.

## Локальная разработка

Поднять только PostgreSQL:

```bash
docker compose up -d postgres
```

Backend:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8001
```

Если команда создания venv недоступна, установите пакет `python3.14-venv` средствами вашей ОС.

Frontend:

```bash
cd frontend
npm ci
npm run dev
```

Vite dev server проксирует `/api` на `http://localhost:8001`.

## Переменные окружения

| Переменная | Назначение | Значение по умолчанию |
|---|---|---|
| `POSTGRES_DB` | Имя базы данных | `adrobot` |
| `POSTGRES_USER` | Пользователь PostgreSQL | `adrobot` |
| `POSTGRES_PASSWORD` | Пароль PostgreSQL | `adrobot`, если не задано; в `.env.example` — `change-me` |
| `POSTGRES_PORT` | Порт PostgreSQL на хосте | `5433` |
| `POSTGRES_TEST_DB` | Имя отдельной БД для тестов | `adrobot_test` |
| `DATABASE_URL` | URL БД для локального Backend | `postgresql+psycopg://adrobot:adrobot@localhost:5433/adrobot`, если не задано; в `.env.example` — с `change-me` |
| `TEST_DATABASE_URL` | URL тестовой БД для локальных тестов | Собирается в Docker Compose; вне Docker не задан |
| `APP_ENV` | Окружение приложения | `development` |
| `LOG_LEVEL` | Уровень логирования | `INFO` |
| `BACKEND_PORT` | Порт Backend на хосте | `8001` |
| `FRONTEND_PORT` | Порт Frontend на хосте | `3000` |
| `KEITARO_CLIENT` | Клиент Keitaro: `keitaro_client` (реальный API) или `keitaro_client_local` (in-memory имитатор) | `keitaro_client` |
| `KEITARO_BASE_URL` | Адрес трекера Keitaro; `/admin_api/v1` добавляется клиентом при необходимости | — |
| `KEITARO_API_KEY` | API-ключ Keitaro | — |
| `KEITARO_TIMEOUT` | Таймаут запросов к Keitaro, секунды | `30` |
| `KEITARO_LOCAL_DEMO_FETCH` | Для `keitaro_client_local`: Fetch возвращает Offers 107–109 в первом Offer-потоке любой кампании | `false` |
| `CAMPAIGN_AUTO_PUBLISH` | Публиковать стартовый набор сразу после создания кампании | `false` |

В Docker Compose `DATABASE_URL` для Backend собирается автоматически с хостом `postgres`. Значение `DATABASE_URL` из `.env` используется при локальном запуске Backend.

## Campaign Creator

Campaign Creator реализован в `backend/app/services/campaign_creator_service.py`,
`backend/app/services/campaign_service.py` и
`backend/app/services/campaign_publishing_service.py`.

API:

| Метод | Endpoint | Назначение |
|---|---|---|
| `GET` | `/offers?search=...` | Список Offers Keitaro с поиском по имени или ID |
| `GET` | `/offers/{offer_id}` | Offer Keitaro по ID |
| `GET` | `/campaigns` | Список локальных кампаний для Frontend |
| `POST` | `/campaigns` | Создание локального стартового набора |
| `GET` | `/campaigns/{campaign_id}` | Получение кампании с потоками и Offers |
| `POST` | `/campaigns/{campaign_id}/publish` | Публикация стартового набора в Keitaro |
| `POST` | `/campaigns/{campaign_id}/reconcile` | Проверка результата публикации |

Создание кампании принимает `name`, `geo_code`, `keitaro_offer_id`,
`domain_id`, `group_id`, `traffic_source_id`. В одной транзакции создаются:

- кампания;
- Geo Stream с фильтром страны и перенаправлением на Google;
- Offer Stream;
- Offer с весом 100.

`geo_code` сохраняется в Geo Stream, `keitaro_offer_id` — в `streams_offers`.
При `CAMPAIGN_AUTO_PUBLISH=false` создание не обращается к Keitaro. Локальный
`offer_id` выбирается через `GET /offers`.

`Publish` создаёт в Keitaro кампанию и оба стартовых потока, сохраняя
`keitaro_campaign_id`, `keitaro_stream_id` и `keitaro_offer_stream_id`.
При частичном успехе успешные объекты сохраняются, повторная публикация
отправляет только недостающие. Неопределённый результат проверяется через
`reconcile`.

Статусы публикации:

- `draft` — стартовый набор создан локально;
- `publishing` — публикация выполняется;
- `published` — кампания, Geo Stream и Offer Stream с Offer опубликованы;
- `publication_failed` — Keitaro подтвердил ошибку хотя бы одной операции;
- `publication_unknown` — результат хотя бы одной операции неизвестен,
  требуется `reconcile`.

Кнопка `Publish` скрывается только при `published`; для `draft`,
`publication_failed` и `publication_unknown` она доступна, а во время
`publishing` блокируется.

При `CAMPAIGN_AUTO_PUBLISH=true` публикация запускается сразу после создания
кампании. Если автопубликация завершилась ошибкой, локальная кампания
сохраняется и может быть опубликована повторно. Если режим включён, а Keitaro
не настроен, приложение не запускается.

## Campaign Editor

Campaign Editor реализован в:

- `backend/app/services/stream_editor_service.py` — локальные операции;
- `backend/app/services/stream_sync_service.py` — `Fetch Streams from KT`;
- `backend/app/services/stream_push_service.py` — `Push to KT`;
- `backend/app/services/offer_weight_service.py` — веса и округление.

API:

| Метод | Endpoint | Назначение |
|---|---|---|
| `GET` | `/campaigns/{id}/streams` | Потоки, Offers и флаги редактора |
| `GET` | `/campaigns/{id}/streams/{stream_id}` | Поток с Offers |
| `GET` | `/campaigns/{id}/streams/{stream_id}/offers` | Offers потока |
| `GET` | `/campaigns/{id}/streams/{stream_id}/offers/available?search=` | Offers Keitaro, не привязанные к потоку |
| `POST` | `/campaigns/{id}/streams/{stream_id}/offers` | Локально добавить Offer |
| `DELETE` | `/campaigns/{id}/streams/{stream_id}/offers/{offer_link_id}` | Локально удалить Offer |
| `POST` | `.../offers/{offer_link_id}/restore` | `BRING BACK` |
| `POST` | `.../offers/{offer_link_id}/pin` | `Pin` |
| `DELETE` | `.../offers/{offer_link_id}/pin` | Снять `Pin` |
| `POST` | `/campaigns/{id}/streams/fetch` | `Fetch Streams from KT` |
| `POST` | `/campaigns/{id}/streams/push` | `Push to KT` |
| `POST` | `/campaigns/{id}/streams/cancel` | `Cancel` |

Поведение:

- редактор доступен для опубликованной кампании; для черновика доступен просмотр;
- локальные операции не обращаются к Keitaro;
- `Fetch` требует опубликованную кампанию, сопоставляет потоки и Offers,
  сохраняет неопубликованные изменения, помечает отсутствующие
  синхронизированные Offers как `removed` и не перераспределяет веса;
- `Push` использует read-modify-write: получает поток, проверяет конфликты,
  отправляет полный массив активных Offers и сохраняет частичный успех;
- `Cancel` восстанавливает снимки последнего синхронизированного состояния;
- ответ редактора содержит `has_pending_changes`, `editor_status`, `can_fetch`,
  `can_push`, `can_cancel`;
- `Push` возвращает `result` (`success` / `partial` / `failed` / `no_changes`)
  и список ошибок.

**Live-проверка:** 2026-11-24 на тестовом стенде Keitaro подтверждено, что
`PUT /streams/{id}` с массивом `offers` заменяет состав целиком; Offer,
исключённый из массива, удаляется; ответ содержит полный состав. Подробности —
`docs/keitaro-api-analysis.md`, раздел 16, и `docs/final-review-report.md`,
раздел 14.

## Frontend

Frontend реализован в `frontend/src/`:

- `views/CampaignListView.vue` — список кампаний, кнопка создания и переход по
  кнопке «Редактировать»;
- `components/CampaignCreateModal.vue` — создание кампании в модальном окне;
- `views/CampaignView.vue` — карточка кампании: Offer Stream сверху, Geo Stream
  снизу, Offers, `Publish`, `Fetch`, `Push`, `Cancel`;
- `api/` — централизованный клиент Backend API и модули `campaigns`,
  `streams`, `offers`;
- `components/` — переиспользуемые UI-компоненты;
- `utils/` — форматирование весов, дат и статусов.

Создание кампании реализовано; редактирование кампании и `Save` не
реализуются. Создание, редактирование и удаление потоков также не
реализуются. CRUD выполняется только для Offers внутри существующего
Offer Stream. Веса пересчитывает Backend: при добавлении,
удалении и восстановлении Offer, а также при снятии `Pin`; зафиксированные
веса не участвуют в перераспределении. Frontend только отображает значения из
ответа Backend.

### API-типы

TypeScript-типы генерируются из OpenAPI Backend:

```bash
# Backend должен быть запущен на http://localhost:8001
cd frontend
npm run api:types
```

Файл `frontend/src/api/generated/schema.d.ts` генерируется автоматически и не
редактируется вручную. После изменения Backend API повторите команду.

### Проверка Frontend без Keitaro

Запустите Backend с локальным клиентом:

```dotenv
KEITARO_CLIENT=keitaro_client_local
```

Затем:

```bash
cd frontend
npm run dev
```

Доступны создание кампании, `Publish`, `Fetch`, `Push`, `Cancel` и работа с
Offers на предзаполненных тестовых данных. Состояние локального клиента
сбрасывается при перезапуске Backend.

## Keitaro Client

Компонент реализован в `backend/app/clients/`. Подробная документация —
[`docs/keitaro-client.md`](docs/keitaro-client.md).

- Авторизация выполняется через заголовок `Api-Key`.
- `KEITARO_BASE_URL` задаёт адрес трекера; если путь `/admin_api/v1`
  отсутствует, клиент добавляет его автоматически.
- API Key хранится только на Backend и не передаётся во Frontend.
- Клиент не выполняет автоматических повторов изменяющих запросов.
- Тесты клиента используют mock HTTP и не обращаются к реальному Keitaro.

### Локальный режим без Keitaro

Для разработки и проверки Frontend без доступного Keitaro используется
локальный in-memory клиент:

```dotenv
KEITARO_CLIENT=keitaro_client_local
```

В этом режиме `KEITARO_BASE_URL` и `KEITARO_API_KEY` не требуются. Клиент
имитирует кампании, потоки, Offers и справочники; данные хранятся в памяти
Backend и сбрасываются при его перезапуске. Предзаполнен набор тестовых
Offers с ID 101–110.

Вернуться к реальному API:

```dotenv
KEITARO_CLIENT=keitaro_client
```

### Live-проверка

2026-11-24 на тестовом стенде Keitaro выполнены live smoke и полный E2E через
Backend + PostgreSQL: Publish, Fetch, Push, ADD, REMOVE, BRING BACK, Cancel и
обнаружение внешнего удаления Offer. Подтверждено, что `PUT /streams/{id}`
заменяет `offers` целиком, а Offer, исключённый из массива, удаляется.

Тестовые данные стенда: домен 1813, группа кампаний 10332, источник 836,
Offers 18001–18170. API-ключ задаётся в `.env` и не документируется. Для
работы против стенда:

```dotenv
KEITARO_CLIENT=keitaro_client
KEITARO_BASE_URL=https://keitaro-for-tests.etolegko.com/admin_api/v1
KEITARO_API_KEY=<ключ из .env>
```

Подробности: `docs/keitaro-api-analysis.md` (раздел 16) и
`docs/final-review-report.md` (раздел 14).

## Архитектура взаимодействия

```text
Браузер
   |
   v
Frontend (nginx, порт 80)
   |  /api/*  ->  backend:8000/*
   v
Backend (FastAPI, порт 8000)
   |
   +--> PostgreSQL (порт 5432)
   |
   +--> Keitaro API (KeitaroClient или KeitaroClientLocal)
```

Frontend не подключается к PostgreSQL или Keitaro напрямую и не содержит API-ключ Keitaro.

## Безопасность

- `.env` не включается в Git.
- API-ключ Keitaro хранится только на Backend.
- В `.env.example` нет реальных секретов.
- Backend не выводит секреты в логи и ответы API.
- Значения по умолчанию для PostgreSQL предназначены только для локальной разработки.

## Ограничения текущего этапа

- Созданы таблицы кампаний, потоков и связей офферов.
- Campaign Editor реализован для существующих стартовых потоков; создание и
  редактирование самих потоков не входят в согласованный объём (два стартовых
  потока создаются в KTR-04, далее — только CRUD Offers).
- Редактирование кампании и `Save` не реализуются; кампания создаётся один раз
  через модальное окно Campaign Creator.
- `PUT /streams/{id}` и удаление Offer через массив `offers` подтверждены
  live-проверкой 2026-11-24 на тестовом стенде (см.
  `docs/keitaro-api-analysis.md`, раздел 16).
- `geo_code` и `keitaro_offer_id` не хранятся в кампании: `geo_code` находится
  в Geo Stream, `keitaro_offer_id` — в `streams_offers`.
- Нет авторизации пользователей.
- `/health` проверяет только доступность приложения и PostgreSQL.
- `CLAUDE.md`, `docs/keitaro-api.yaml` и `docs/references/` исключены из Git:
  это предоставляемые материалы и локальные инструкции. Для запуска проекта
  они не требуются, но в чистом клонировании их не будет.

Финальная проверка KTR-07 выполнена. Итоговый отчёт, найденные и исправленные
проблемы, известные ограничения и оценка готовности:
[`docs/final-review-report.md`](docs/final-review-report.md).

Исследование Keitaro API: `docs/keitaro-api-analysis.md`.

## Диагностика

Имена контейнеров: `adrobot-postgres`, `adrobot-backend`, `adrobot-frontend`.

Проверить состояние сервисов:

```bash
docker compose ps
```

Если изменить `POSTGRES_PASSWORD` после первого запуска, PostgreSQL не применит новый пароль к существующему volume. Обновите пароль пользователя через `ALTER USER` или пересоздайте volume командой `docker compose down -v` (удалит данные).

Посмотреть логи:

```bash
docker compose logs -f backend
docker compose logs -f frontend
docker compose logs -f postgres
```

Если порт занят, измените соответствующую переменную в `.env` (`BACKEND_PORT`, `FRONTEND_PORT`, `POSTGRES_PORT`) и перезапустите Compose.

Для PostgreSQL 18 volume монтируется в `/var/lib/postgresql`, поскольку данные находятся в `/var/lib/postgresql/18/docker`. Не заменяйте этот путь путём `/var/lib/postgresql/data` от PostgreSQL 17 и ниже.
