"""Тесты Fetch Streams from KT."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.dependencies import get_keitaro_client, get_optional_keitaro_client
from app.clients.keitaro_client import KeitaroClient
from app.clients.keitaro_errors import KeitaroHTTPError
from app.clients.keitaro_schemas import KeitaroOffer
from app.main import app
from app.models import Campaign, StreamOffer
from app.models.enums import PublishStatus, SyncStatus


def _offer_stream(data: dict[str, Any]) -> dict[str, Any]:
    return next(stream for stream in data["streams"] if stream["kind"] == "offer")


def _find_offer(data: dict[str, Any], offer_id: int) -> dict[str, Any]:
    return next(
        offer for offer in _offer_stream(data)["offers"] if offer["keitaro_offer_id"] == offer_id
    )


def _remote_geo(
    factory: Callable[..., Any],
    *,
    stream_id: int = 100,
    code: str = "AU",
) -> Any:
    return factory(
        stream_id,
        name="Geo",
        campaign_id=777,
        stream_schema="redirect",
        action_type="http",
        action_payload="https://google.com",
        filters=[{"name": "country", "mode": "accept", "payload": [code]}],
    )


def _remote_offer_stream(
    factory: Callable[..., Any],
    *,
    stream_id: int = 101,
    offers: list[dict[str, Any]] | None = None,
) -> Any:
    return factory(
        stream_id,
        name="Offers",
        campaign_id=777,
        stream_schema="landings",
        action_type="http",
        action_payload=None,
        offers=offers or [],
    )


async def _published_campaign(
    campaign_factory: Callable[..., Awaitable[Campaign]],
    **kwargs: Any,
) -> Campaign:
    params = {
        "publish_status": PublishStatus.PUBLISHED.value,
        "keitaro_campaign_id": 777,
        "stream_status": SyncStatus.SYNCED.value,
        "geo_keitaro_stream_id": 100,
        "offer_keitaro_stream_id": 101,
        "offer_keitaro_offer_stream_id": 501,
    }
    params.update(kwargs)
    return await campaign_factory(**params)


async def _mark_offers_synced(
    session_factory: async_sessionmaker[AsyncSession],
    offers: list[tuple[uuid.UUID, str, int]],
) -> None:
    """Перевести Offers в синхронизированное состояние для теста."""
    async with session_factory() as session:
        for offer_id, weight, link_id in offers:
            offer = await session.get(StreamOffer, offer_id)
            assert offer is not None
            offer.weight = Decimal(weight)
            offer.keitaro_offer_stream_id = link_id
            offer.sync_status = SyncStatus.SYNCED.value
            offer.synced_weight = Decimal(weight)
            offer.synced_is_archived = False
            offer.synced_is_weight_locked = False
        await session.commit()


async def test_fetch_existing_streams(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    assert data["editor_status"] == "synced"
    assert data["has_pending_changes"] is False
    assert len(data["streams"]) == 2
    offer_stream = _offer_stream(data)
    assert offer_stream["keitaro_stream_id"] == 101
    assert offer_stream["offers"][0]["weight"] == 100.0
    assert fake_keitaro.get_campaign_streams_calls == [777]
    assert fake_keitaro.create_stream_calls == []
    assert fake_keitaro.update_stream_calls == []


async def test_fetch_restores_pin_after_remote_removal(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Сохранять Pin при исчезновении Offer в Keitaro."""
    campaign = await _published_campaign(
        campaign_factory,
        offer_is_weight_locked=True,
    )
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(keitaro_stream_factory, offers=[]),
    ]

    fetched = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert fetched.status_code == 200
    fetched_data = fetched.json()
    removed = _find_offer(fetched_data, 10)
    assert removed["is_archived"] is True
    assert removed["weight"] == 0.0
    assert removed["is_weight_locked"] is False

    restored = await client.post(
        f"/campaigns/{campaign.id}/streams/"
        f"{_offer_stream(fetched_data)['id']}/offers/{removed['id']}/restore"
    )

    assert restored.status_code == 200
    restored_offer = _find_offer(restored.json(), 10)
    assert restored_offer["is_archived"] is False
    assert restored_offer["is_weight_locked"] is True
    assert restored_offer["weight"] == 100.0


async def test_fetch_restores_pin_after_remote_disable(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Сохранять Pin при отключении Offer в Keitaro."""
    campaign = await _published_campaign(
        campaign_factory,
        offer_is_weight_locked=True,
    )
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[
                {
                    "id": 501,
                    "offer_id": 10,
                    "share": 100,
                    "state": "disabled",
                }
            ],
        ),
    ]

    fetched = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert fetched.status_code == 200
    fetched_data = fetched.json()
    disabled = _find_offer(fetched_data, 10)
    assert disabled["is_archived"] is True
    assert disabled["is_weight_locked"] is False

    restored = await client.post(
        f"/campaigns/{campaign.id}/streams/"
        f"{_offer_stream(fetched_data)['id']}/offers/{disabled['id']}/restore"
    )

    assert restored.status_code == 200
    restored_offer = _find_offer(restored.json(), 10)
    assert restored_offer["is_archived"] is False
    assert restored_offer["is_weight_locked"] is True
    assert restored_offer["weight"] == 100.0


async def test_fetch_fills_offer_names_from_catalog(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Заполнять имена Offers из глобального каталога Keitaro."""
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[
                {"id": 501, "offer_id": 10, "share": 60, "state": "active"},
                {"id": 502, "offer_id": 11, "share": 40, "state": "active"},
            ],
        ),
    ]
    fake_keitaro.offers = [
        KeitaroOffer(id=10, name="Offer Ten"),
        KeitaroOffer(id=11, name="Offer Eleven"),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    offers = {
        offer["keitaro_offer_id"]: offer for offer in _offer_stream(response.json())["offers"]
    }
    assert offers[10]["name"] == "Offer Ten"
    assert offers[11]["name"] == "Offer Eleven"
    assert fake_keitaro.get_offers_calls == 1


async def test_fetch_keeps_names_when_catalog_unavailable(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Не прерывать Fetch, если каталог Offers недоступен."""
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
        ),
    ]
    fake_keitaro.get_offers_error = KeitaroHTTPError(
        "Keitaro unavailable",
        method="GET",
        path="/offers",
        status_code=500,
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    assert "Не удалось получить названия Offers из Keitaro" in data["warnings"]
    assert _offer_stream(data)["offers"][0]["name"] is None


async def test_fetch_fills_offer_names_with_real_client(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Обогащать имена через GET /offers реального HTTP-клиента."""
    campaign = await _published_campaign(campaign_factory)
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        if request.url.path == "/admin_api/v1/campaigns/777/streams":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 100,
                        "campaign_id": 777,
                        "name": "Geo",
                        "schema": "redirect",
                        "action_type": "http",
                        "action_payload": "https://google.com",
                        "filters": [
                            {
                                "name": "country",
                                "mode": "accept",
                                "payload": ["AU"],
                            }
                        ],
                        "offers": [],
                    },
                    {
                        "id": 101,
                        "campaign_id": 777,
                        "name": "Offers",
                        "schema": "landings",
                        "action_type": "http",
                        "action_payload": None,
                        "filters": [],
                        "offers": [
                            {
                                "id": 501,
                                "offer_id": 10,
                                "share": 60,
                                "state": "active",
                            },
                            {
                                "id": 502,
                                "offer_id": 11,
                                "share": 40,
                                "state": "active",
                            },
                        ],
                    },
                ],
            )
        if request.url.path == "/admin_api/v1/offers":
            return httpx.Response(
                200,
                json=[
                    {"id": 10, "name": "Offer Ten", "state": "active"},
                    {"id": 11, "name": "Offer Eleven", "state": "active"},
                ],
            )
        return httpx.Response(404)

    real_client = KeitaroClient(
        base_url="https://keitaro.test/admin_api/v1",
        api_key="test-api-key",
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    app.dependency_overrides[get_keitaro_client] = lambda: real_client
    app.dependency_overrides[get_optional_keitaro_client] = lambda: real_client
    try:
        response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")
    finally:
        app.dependency_overrides.pop(get_keitaro_client, None)
        app.dependency_overrides.pop(get_optional_keitaro_client, None)
        await real_client.aclose()

    assert response.status_code == 200
    offers = {
        offer["keitaro_offer_id"]: offer for offer in _offer_stream(response.json())["offers"]
    }
    assert offers[10]["name"] == "Offer Ten"
    assert offers[11]["name"] == "Offer Eleven"
    assert "/admin_api/v1/offers" in requested_paths


async def test_fetch_adds_new_offer_and_updates_weight(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[
                {"id": 501, "offer_id": 10, "share": 60, "state": "active"},
                {"id": 502, "offer_id": 11, "share": 40, "state": "active"},
            ],
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    offers = _offer_stream(response.json())["offers"]
    assert {offer["keitaro_offer_id"]: offer["weight"] for offer in offers} == {
        10: 60.0,
        11: 40.0,
    }
    assert all(offer["sync_status"] == "synced" for offer in offers)


async def test_fetch_marks_missing_synced_offer_removed(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    test_session_factory: async_sessionmaker[AsyncSession],
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 11},
    )
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    stored_stream = next(s for s in stored.streams if s.kind == "offer")
    offers = {offer.keitaro_offer_id: offer for offer in stored_stream.offers}
    await _mark_offers_synced(
        test_session_factory,
        [
            (offers[10].id, "50", 501),
            (offers[11].id, "50", 502),
        ],
    )
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 50, "state": "active"}],
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    offers = {offer["keitaro_offer_id"]: offer for offer in _offer_stream(data)["offers"]}
    assert offers[10]["weight"] == 50.0
    assert offers[10]["sync_status"] == "synced"
    assert offers[11]["is_archived"] is True
    assert offers[11]["weight"] == 0.0
    assert offers[11]["sync_status"] == "removed"
    assert data["has_pending_changes"] is False


async def test_fetch_preserves_pending_changes(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 11},
    )
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    offers = {offer["keitaro_offer_id"]: offer for offer in _offer_stream(data)["offers"]}
    assert offers[10]["weight"] == 50.0
    assert offers[10]["sync_status"] == "pending_update"
    assert offers[11]["weight"] == 50.0
    assert offers[11]["sync_status"] == "pending_create"
    assert data["has_pending_changes"] is True


async def test_fetch_error_does_not_change_local_data(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.get_campaign_streams_error = KeitaroHTTPError(
        "Keitaro unavailable",
        method="GET",
        path="/campaigns/777/streams",
        status_code=500,
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 502
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    stored_stream = next(s for s in stored.streams if s.kind == "offer")
    offer = stored_stream.offers[0]
    assert offer.weight == Decimal("100")
    assert offer.sync_status == SyncStatus.SYNCED.value


async def test_fetch_restores_missing_streams(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = []
    fake_keitaro.stream_results["Geo"] = _remote_geo(
        keitaro_stream_factory,
        stream_id=200,
    )
    fake_keitaro.stream_results["Offers"] = _remote_offer_stream(
        keitaro_stream_factory,
        stream_id=201,
        offers=[{"id": 601, "offer_id": 10, "share": 100, "state": "active"}],
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    streams = {stream["kind"]: stream for stream in data["streams"]}
    assert streams["geo"]["keitaro_stream_id"] == 200
    assert streams["offer"]["keitaro_stream_id"] == 201
    assert streams["offer"]["offers"][0]["keitaro_offer_stream_id"] == 601
    assert streams["offer"]["offers"][0]["sync_status"] == "synced"
    assert [call.name for call in fake_keitaro.create_stream_calls] == [
        "Geo",
        "Offers",
    ]


async def test_fetch_partial_restore_then_creates_only_missing(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = []
    fake_keitaro.stream_results["Geo"] = _remote_geo(
        keitaro_stream_factory,
        stream_id=200,
    )
    fake_keitaro.stream_errors["Offers"] = KeitaroHTTPError(
        "Stream create failed",
        method="POST",
        path="/streams",
        status_code=500,
    )

    first = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert first.status_code == 200
    first_data = first.json()
    first_offer_stream = _offer_stream(first_data)
    assert first_offer_stream["sync_status"] == "failed"
    assert first_data["warnings"]

    fake_keitaro.stream_errors.clear()
    fake_keitaro.campaign_streams = [_remote_geo(keitaro_stream_factory, stream_id=200)]
    fake_keitaro.stream_results["Offers"] = _remote_offer_stream(
        keitaro_stream_factory,
        stream_id=201,
        offers=[{"id": 601, "offer_id": 10, "share": 100, "state": "active"}],
    )

    second = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert second.status_code == 200
    second_data = second.json()
    assert len(second_data["streams"]) == 2
    assert _offer_stream(second_data)["keitaro_stream_id"] == 201
    assert _offer_stream(second_data)["sync_status"] == "synced"
    assert [call.name for call in fake_keitaro.create_stream_calls] == [
        "Geo",
        "Offers",
        "Offers",
    ]


async def test_fetch_imports_new_remote_stream(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
        ),
        _remote_offer_stream(
            keitaro_stream_factory,
            stream_id=102,
            offers=[{"id": 701, "offer_id": 12, "share": 100, "state": "active"}],
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    assert len(data["streams"]) == 3
    new_stream = next(stream for stream in data["streams"] if stream["keitaro_stream_id"] == 102)
    assert new_stream["kind"] == "offer"
    assert new_stream["offers"][0]["keitaro_offer_id"] == 12
    assert new_stream["offers"][0]["sync_status"] == "synced"
    assert data["has_pending_changes"] is False


async def test_fetch_ambiguous_remote_stream_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(
        campaign_factory,
        offer_keitaro_stream_id=None,
    )
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(keitaro_stream_factory, stream_id=101),
        _remote_offer_stream(keitaro_stream_factory, stream_id=102),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 409


async def test_fetch_skips_unsupported_remote_stream(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    unsupported = keitaro_stream_factory(
        300,
        name="Action",
        campaign_id=777,
        stream_schema="action",
        action_type="http",
        action_payload=None,
    )
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
        ),
        unsupported,
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    assert len(data["streams"]) == 2
    assert any("неподдерживаемый" in warning for warning in data["warnings"])


async def test_fetch_resolves_unknown_active_offer_absent_in_keitaro(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    test_session_factory: async_sessionmaker[AsyncSession],
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    stored_stream = next(s for s in stored.streams if s.kind == "offer")
    offer_id = stored_stream.offers[0].id
    async with test_session_factory() as session:
        offer = await session.get(StreamOffer, offer_id)
        assert offer is not None
        offer.sync_status = SyncStatus.UNKNOWN.value
        await session.commit()
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(keitaro_stream_factory, offers=[]),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    offer = _offer_stream(data)["offers"][0]
    assert offer["sync_status"] == "pending_create"
    assert offer["keitaro_offer_stream_id"] is None
    assert data["can_push"] is True
    assert data["warnings"]


async def test_fetch_resolves_unknown_active_offer_present_in_keitaro(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    test_session_factory: async_sessionmaker[AsyncSession],
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    stored_stream = next(s for s in stored.streams if s.kind == "offer")
    offer_id = stored_stream.offers[0].id
    async with test_session_factory() as session:
        offer = await session.get(StreamOffer, offer_id)
        assert offer is not None
        offer.sync_status = SyncStatus.UNKNOWN.value
        await session.commit()
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert response.status_code == 200
    data = response.json()
    offer = _offer_stream(data)["offers"][0]
    assert offer["sync_status"] == "synced"
    assert offer["weight"] == 100.0
    assert data["has_pending_changes"] is False


async def test_repeated_fetch_does_not_create_duplicates(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = [
        _remote_geo(keitaro_stream_factory),
        _remote_offer_stream(
            keitaro_stream_factory,
            offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
        ),
    ]

    first = await client.post(f"/campaigns/{campaign.id}/streams/fetch")
    second = await client.post(f"/campaigns/{campaign.id}/streams/fetch")

    assert first.status_code == 200
    assert second.status_code == 200
    first_data = first.json()
    second_data = second.json()
    assert len(first_data["streams"]) == 2
    assert len(second_data["streams"]) == 2
    assert len(_offer_stream(second_data)["offers"]) == 1
    assert fake_keitaro.create_stream_calls == []
