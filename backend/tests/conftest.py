"""Общие фикстуры тестов Backend."""

from __future__ import annotations

import os
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import selectinload

from app.api.dependencies import (
    get_db_session,
    get_keitaro_client,
    get_optional_keitaro_client,
)
from app.clients.keitaro_errors import KeitaroHTTPError
from app.clients.keitaro_schemas import (
    KeitaroCampaign,
    KeitaroCampaignCreate,
    KeitaroOffer,
    KeitaroStream,
    KeitaroStreamCreate,
    KeitaroStreamUpdate,
)
from app.core.config import get_settings
from app.main import app
from app.models import (
    Base,
    Campaign,
    CampaignState,
    PublishStatus,
    Stream,
    StreamKind,
    StreamOffer,
    SyncStatus,
)


class HealthySession:
    """Заглушка сессии, успешно выполняющая запросы."""

    async def execute(self, *args: Any, **kwargs: Any) -> None:
        """Имитировать успешный запрос к PostgreSQL."""


class FailingSession:
    """Заглушка сессии, имитирующая недоступность PostgreSQL."""

    async def execute(self, *args: Any, **kwargs: Any) -> None:
        """Имитировать ошибку подключения к PostgreSQL."""
        raise SQLAlchemyError("database is unavailable")


class FakeKeitaroClient:
    """Тестовый двойник KeitaroClient."""

    def __init__(self) -> None:
        self.create_calls: list[KeitaroCampaignCreate] = []
        self.get_campaigns_calls: list[tuple[int | None, int | None]] = []
        self.get_offers_calls = 0
        self.get_offer_calls: list[int] = []
        self.create_result: KeitaroCampaign | None = None
        self.create_error: Exception | None = None
        self.campaign_pages: list[list[KeitaroCampaign]] = []
        self.get_campaigns_error: Exception | None = None
        self.offers: list[KeitaroOffer] = []
        self.get_offers_error: Exception | None = None
        self.offer_by_id: dict[int, KeitaroOffer] = {}
        self.get_offer_error: Exception | None = None
        self.create_stream_calls: list[KeitaroStreamCreate] = []
        self.update_stream_calls: list[tuple[int, KeitaroStreamUpdate]] = []
        self.get_campaign_streams_calls: list[int] = []
        self.get_stream_calls: list[int] = []
        self.stream_results: dict[str, KeitaroStream] = {}
        self.stream_errors: dict[str, Exception] = {}
        self.get_stream_results: dict[int, KeitaroStream] = {}
        self.get_stream_errors: dict[int, Exception] = {}
        self.update_stream_results: dict[int, KeitaroStream] = {}
        self.update_stream_errors: dict[int, Exception] = {}
        self.campaign_streams: list[KeitaroStream] = []
        self.get_campaign_streams_error: Exception | None = None

    async def create_campaign(
        self,
        payload: KeitaroCampaignCreate,
    ) -> KeitaroCampaign:
        """Записать вызов и вернуть заданный результат или ошибку."""
        self.create_calls.append(payload)
        if self.create_error is not None:
            raise self.create_error
        if self.create_result is None:
            raise AssertionError("create_result не задан")
        return self.create_result

    async def get_campaigns(
        self,
        *,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[KeitaroCampaign]:
        """Вернуть страницу кампаний по offset/limit."""
        self.get_campaigns_calls.append((offset, limit))
        if self.get_campaigns_error is not None:
            raise self.get_campaigns_error
        page_size = limit or 100
        start = offset or 0
        page_index = start // page_size if page_size > 0 else 0
        if page_index >= len(self.campaign_pages):
            return []
        return list(self.campaign_pages[page_index])

    async def create_stream(
        self,
        payload: KeitaroStreamCreate,
    ) -> KeitaroStream:
        """Записать вызов создания потока и вернуть заданный результат."""
        self.create_stream_calls.append(payload)
        error = self.stream_errors.get(payload.name)
        if error is not None:
            raise error
        result = self.stream_results.get(payload.name)
        if result is None:
            raise AssertionError(f"stream_result для {payload.name} не задан")
        return result

    async def update_stream(
        self,
        stream_id: int,
        payload: KeitaroStreamUpdate,
    ) -> KeitaroStream:
        """Записать вызов обновления потока и вернуть заданный результат."""
        self.update_stream_calls.append((stream_id, payload))
        error = self.update_stream_errors.get(stream_id)
        if error is not None:
            raise error
        result = self.update_stream_results.get(stream_id)
        if result is None:
            raise AssertionError(f"update_stream_result для {stream_id} не задан")
        return result

    async def get_campaign_streams(
        self,
        campaign_id: int,
        *,
        demo_fetch: bool = False,
    ) -> list[KeitaroStream]:
        """Вернуть заданные удалённые потоки кампании."""
        self.get_campaign_streams_calls.append(campaign_id)
        if self.get_campaign_streams_error is not None:
            raise self.get_campaign_streams_error
        return list(self.campaign_streams)

    async def get_stream(self, stream_id: int) -> KeitaroStream:
        """Вернуть заданный удалённый поток по ID."""
        self.get_stream_calls.append(stream_id)
        error = self.get_stream_errors.get(stream_id)
        if error is not None:
            raise error
        result = self.get_stream_results.get(stream_id)
        if result is None:
            raise AssertionError(f"get_stream_result для {stream_id} не задан")
        return result

    async def get_offers(self) -> list[KeitaroOffer]:
        """Вернуть заданный список Offers."""
        self.get_offers_calls += 1
        if self.get_offers_error is not None:
            raise self.get_offers_error
        return list(self.offers)

    async def get_offer(self, offer_id: int) -> KeitaroOffer:
        """Вернуть Offer по ID или ошибку 404."""
        self.get_offer_calls.append(offer_id)
        if self.get_offer_error is not None:
            raise self.get_offer_error
        offer = self.offer_by_id.get(offer_id)
        if offer is None:
            raise KeitaroHTTPError(
                f"Keitaro API вернул HTTP 404: GET /offers/{offer_id}",
                method="GET",
                path=f"/offers/{offer_id}",
                status_code=404,
                error_message="Entity not found",
            )
        return offer


def _database_name_from_url(url: str) -> str:
    """Извлечь и проверить имя базы данных из URL."""
    parsed = make_url(url)
    if not parsed.database or not re.fullmatch(r"[A-Za-z0-9_]+", parsed.database):
        raise pytest.UsageError("Некорректное имя тестовой базы данных")
    return parsed.database


def _validate_test_database(url: str) -> None:
    """Не разрешать использовать рабочую БД приложения для тестов."""
    test_name = _database_name_from_url(url)
    app_name = make_url(get_settings().database_url.get_secret_value()).database
    if not app_name or test_name == app_name:
        raise pytest.UsageError(
            "TEST_DATABASE_URL указывает на ту же базу, что DATABASE_URL. "
            "Для тестов нужна отдельная база данных."
        )


def _ensure_database(url: str) -> None:
    """Создать базу данных, если она ещё не существует."""
    parsed = make_url(url)
    db_name = _database_name_from_url(url)
    maintenance_url = parsed.set(database="postgres")
    engine = create_engine(maintenance_url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": db_name},
            ).scalar_one_or_none()
            if exists is None:
                connection.execute(text(f'CREATE DATABASE "{db_name}"'))
    finally:
        engine.dispose()


def _drop_database(url: str) -> None:
    """Удалить временную базу данных."""
    parsed = make_url(url)
    db_name = _database_name_from_url(url)
    maintenance_url = parsed.set(database="postgres")
    engine = create_engine(maintenance_url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)'))
    finally:
        engine.dispose()


def make_keitaro_campaign(
    campaign_id: int = 123,
    *,
    alias: str = "adrobot-test",
    name: str = "Keitaro Campaign",
) -> KeitaroCampaign:
    """Создать правдоподобный ответ кампании Keitaro."""
    return KeitaroCampaign.model_validate(
        {
            "id": campaign_id,
            "name": name,
            "alias": alias,
            "state": "active",
        }
    )


def make_keitaro_offer(
    offer_id: int = 10,
    *,
    name: str = "Keitaro Offer",
) -> KeitaroOffer:
    """Создать правдоподобный ответ Offer Keitaro."""
    return KeitaroOffer.model_validate(
        {
            "id": offer_id,
            "name": name,
            "state": "active",
            "action_type": "http",
            "action_payload": "https://offer.example.com",
            "country": ["US"],
        }
    )


def make_keitaro_stream(
    stream_id: int = 100,
    *,
    name: str = "Geo",
    campaign_id: int = 123,
    stream_schema: str = "redirect",
    action_type: str = "http",
    action_payload: Any = "https://google.com",
    filters: list[dict[str, Any]] | None = None,
    offers: list[dict[str, Any]] | None = None,
) -> KeitaroStream:
    """Создать правдоподобный ответ потока Keitaro."""
    return KeitaroStream.model_validate(
        {
            "id": stream_id,
            "campaign_id": campaign_id,
            "name": name,
            "type": "regular",
            "state": "active",
            "schema": stream_schema,
            "action_type": action_type,
            "action_payload": action_payload,
            "filters": filters or [],
            "offers": offers or [],
        }
    )


@pytest.fixture(scope="session", autouse=True)
def ensure_test_database() -> None:
    """Создать отдельную тестовую БД, если задан TEST_DATABASE_URL."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        return
    _validate_test_database(url)
    _ensure_database(url)


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Вернуть URL тестовой БД или пропустить тест."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL не задан")
    return url


@pytest_asyncio.fixture
async def test_engine(test_database_url: str) -> AsyncIterator[AsyncEngine]:
    """Создать engine и пересоздать схему тестовой БД."""
    engine = create_async_engine(test_database_url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def test_session_factory(
    test_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    """Вернуть фабрику сессий тестовой БД."""
    return async_sessionmaker(test_engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def db_session(
    test_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Вернуть сессию тестовой БД."""
    async with test_session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def override_campaign_db(
    test_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[None]:
    """Подменить сессию БД для тестов API кампаний."""

    async def _get_test_session() -> AsyncIterator[AsyncSession]:
        async with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = _get_test_session
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db_session, None)


@pytest.fixture
def temp_database(test_database_url: str) -> Iterator[str]:
    """Создать временную БД для проверки миграций."""
    parsed = make_url(test_database_url)
    name = f"adrobot_migration_test_{uuid.uuid4().hex[:8]}"
    temp_url = parsed.set(database=name)
    url = temp_url.render_as_string(hide_password=False)
    _ensure_database(url)
    try:
        yield url
    finally:
        _drop_database(url)


@pytest.fixture
def fake_keitaro() -> FakeKeitaroClient:
    """Вернуть тестовый двойник KeitaroClient."""
    return FakeKeitaroClient()


@pytest.fixture
def override_keitaro(fake_keitaro: FakeKeitaroClient) -> Iterator[None]:
    """Подменить KeitaroClient тестовым двойником."""

    app.dependency_overrides[get_keitaro_client] = lambda: fake_keitaro
    app.dependency_overrides[get_optional_keitaro_client] = lambda: fake_keitaro
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_keitaro_client, None)
        app.dependency_overrides.pop(get_optional_keitaro_client, None)


@pytest.fixture
def keitaro_campaign_factory() -> Callable[..., KeitaroCampaign]:
    """Вернуть фабрику ответов кампаний Keitaro."""
    return make_keitaro_campaign


@pytest.fixture
def keitaro_offer_factory() -> Callable[..., KeitaroOffer]:
    """Вернуть фабрику ответов Offers Keitaro."""
    return make_keitaro_offer


@pytest.fixture
def keitaro_stream_factory() -> Callable[..., KeitaroStream]:
    """Вернуть фабрику ответов потоков Keitaro."""
    return make_keitaro_stream


@pytest.fixture
def campaign_create_payload() -> dict[str, Any]:
    """Вернуть валидный payload создания кампании."""
    return {
        "name": "Test Campaign",
        "geo_code": "AU",
        "keitaro_offer_id": 10,
        "keitaro_offer_name": "Test Offer",
        "domain_id": 1,
        "group_id": 2,
        "traffic_source_id": 3,
    }


@pytest_asyncio.fixture
async def campaign_factory(
    test_session_factory: async_sessionmaker[AsyncSession],
) -> Callable[..., Awaitable[Campaign]]:
    """Вернуть фабрику локальных кампаний в тестовой БД."""

    async def factory(
        *,
        alias: str | None = None,
        name: str = "Test Campaign",
        publish_status: str = PublishStatus.DRAFT.value,
        keitaro_campaign_id: int | None = None,
        state: str = CampaignState.ACTIVE.value,
        stream_status: str = SyncStatus.PENDING_CREATE.value,
        offer_status: str | None = None,
        offer_weight: str = "100",
        offer_is_weight_locked: bool = False,
        offer_is_archived: bool = False,
        geo_keitaro_stream_id: int | None = None,
        offer_keitaro_stream_id: int | None = None,
        offer_keitaro_offer_stream_id: int | None = None,
    ) -> Campaign:
        now = datetime.now(UTC)
        campaign_id = uuid.uuid4()
        geo_stream_id = uuid.uuid4()
        offer_stream_id = uuid.uuid4()
        weight = Decimal(offer_weight)
        geo_stream = Stream(
            id=geo_stream_id,
            campaign_id=campaign_id,
            keitaro_stream_id=geo_keitaro_stream_id,
            name="Geo",
            kind=StreamKind.GEO.value,
            keitaro_type="regular",
            stream_schema="redirect",
            action_type="http",
            action_payload="https://google.com",
            geo_code="AU",
            filters=[
                {
                    "name": "country",
                    "mode": "accept",
                    "payload": ["AU"],
                }
            ],
            sync_status=stream_status,
            created_at=now,
            updated_at=now,
        )
        offer_stream = Stream(
            id=offer_stream_id,
            campaign_id=campaign_id,
            keitaro_stream_id=offer_keitaro_stream_id,
            name="Offers",
            kind=StreamKind.OFFER.value,
            keitaro_type="regular",
            stream_schema="landings",
            action_type="http",
            action_payload=None,
            geo_code=None,
            filters=[],
            sync_status=stream_status,
            created_at=now,
            updated_at=now,
        )
        offer_sync_status = offer_status or stream_status
        is_synced = offer_sync_status == SyncStatus.SYNCED.value
        stream_offer = StreamOffer(
            id=uuid.uuid4(),
            stream_id=offer_stream_id,
            keitaro_offer_id=10,
            keitaro_offer_stream_id=offer_keitaro_offer_stream_id,
            name=None,
            weight=weight,
            is_weight_locked=offer_is_weight_locked,
            is_archived=offer_is_archived,
            sync_status=offer_sync_status,
            synced_weight=weight if is_synced else None,
            synced_is_archived=offer_is_archived if is_synced else None,
            synced_is_weight_locked=(offer_is_weight_locked if is_synced else None),
            created_at=now,
            updated_at=now,
        )
        geo_stream.offers = []
        offer_stream.offers = [stream_offer]

        campaign = Campaign(
            id=campaign_id,
            alias=alias or f"adrobot-{uuid.uuid4().hex}",
            name=name,
            domain_id=1,
            group_id=2,
            traffic_source_id=3,
            state=state,
            publish_status=publish_status,
            keitaro_campaign_id=keitaro_campaign_id,
            created_at=now,
            updated_at=now,
            streams=[geo_stream, offer_stream],
        )
        async with test_session_factory() as session:
            session.add(campaign)
            await session.commit()
        return campaign

    return factory


@pytest_asyncio.fixture
async def campaign_reader(
    test_session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[uuid.UUID], Awaitable[Campaign | None]]:
    """Вернуть функцию чтения кампании из свежей сессии."""

    async def read(campaign_id: uuid.UUID) -> Campaign | None:
        async with test_session_factory() as session:
            result = await session.execute(
                select(Campaign)
                .options(selectinload(Campaign.streams).selectinload(Stream.offers))
                .where(Campaign.id == campaign_id)
            )
            return result.scalar_one_or_none()

    return read


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    """Создать HTTP-клиент для тестирования ASGI-приложения."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture
def healthy_session() -> HealthySession:
    """Вернуть успешную заглушку сессии."""
    return HealthySession()


@pytest.fixture
def failing_session() -> FailingSession:
    """Вернуть заглушку сессии с ошибкой."""
    return FailingSession()


@pytest.fixture
def override_db_session() -> Iterator[Callable[[Any], None]]:
    """Подменить зависимость сессии БД на заглушку."""

    def _override(session: Any) -> None:
        app.dependency_overrides[get_db_session] = lambda: session

    yield _override
    app.dependency_overrides.clear()
