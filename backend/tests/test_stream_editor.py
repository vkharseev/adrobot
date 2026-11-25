"""Тесты локальных операций Campaign Editor."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Campaign, Stream, StreamOffer
from app.models.enums import PublishStatus, StreamKind, SyncStatus


def _find_offer_stream(data: dict[str, Any]) -> dict[str, Any]:
    return next(stream for stream in data["streams"] if stream["kind"] == "offer")


def _find_offer(data: dict[str, Any], keitaro_offer_id: int) -> dict[str, Any]:
    stream = _find_offer_stream(data)
    return next(
        offer for offer in stream["offers"] if offer["keitaro_offer_id"] == keitaro_offer_id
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


async def test_editor_view_flags_synced_campaign(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)

    response = await client.get(f"/campaigns/{campaign.id}/streams")

    assert response.status_code == 200
    data = response.json()
    assert data["can_fetch"] is True
    assert data["can_push"] is False
    assert data["can_cancel"] is False
    assert data["has_pending_changes"] is False
    assert data["editor_status"] == "synced"
    offer_stream = _find_offer_stream(data)
    assert offer_stream["has_pending_changes"] is False
    assert offer_stream["editor_status"] == "synced"


async def test_add_offer_redistributes_weights_without_keitaro(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())

    response = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 11, "name": "New Offer"},
    )

    assert response.status_code == 200
    data = response.json()
    first = _find_offer(data, 10)
    second = _find_offer(data, 11)
    assert first["weight"] == 50.0
    assert second["weight"] == 50.0
    assert first["sync_status"] == SyncStatus.PENDING_UPDATE.value
    assert second["sync_status"] == SyncStatus.PENDING_CREATE.value
    assert second["name"] == "New Offer"
    assert data["has_pending_changes"] is True
    assert data["can_push"] is True
    assert data["can_cancel"] is True
    assert fake_keitaro.create_stream_calls == []
    assert fake_keitaro.update_stream_calls == []


async def test_add_duplicate_offer_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())

    response = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 10},
    )

    assert response.status_code == 409


async def test_remove_and_restore_offer(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    offer = stream["offers"][0]

    removed = await client.delete(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{offer['id']}"
    )

    assert removed.status_code == 200
    removed_offer = _find_offer(removed.json(), 10)
    assert removed_offer["is_archived"] is True
    assert removed_offer["weight"] == 0.0
    assert removed_offer["sync_status"] == SyncStatus.PENDING_DELETE.value

    restored = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{offer['id']}/restore"
    )

    assert restored.status_code == 200
    restored_offer = _find_offer(restored.json(), 10)
    assert restored_offer["is_archived"] is False
    assert restored_offer["is_weight_locked"] is False
    assert restored_offer["weight"] == 100.0
    assert restored_offer["sync_status"] == SyncStatus.PENDING_UPDATE.value


async def test_bring_back_restores_pin_and_weight(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Восстанавливать Pin и вес Offer при BRING BACK."""
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    for offer_id in (11, 12):
        await client.post(
            f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
            json={"keitaro_offer_id": offer_id},
        )
    data = (await client.get(f"/campaigns/{campaign.id}/streams")).json()
    stream = _find_offer_stream(data)
    first = _find_offer(data, 10)

    pinned = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{first['id']}/pin"
    )
    assert _find_offer(pinned.json(), 10)["is_weight_locked"] is True

    removed = await client.delete(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{first['id']}"
    )
    removed_offer = _find_offer(removed.json(), 10)
    assert removed_offer["is_archived"] is True
    assert removed_offer["weight"] == 0.0
    assert removed_offer["is_weight_locked"] is False
    assert _find_offer(removed.json(), 11)["weight"] == 50.0
    assert _find_offer(removed.json(), 12)["weight"] == 50.0

    restored = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{first['id']}/restore"
    )
    restored_data = restored.json()
    restored_offer = _find_offer(restored_data, 10)
    assert restored_offer["is_archived"] is False
    assert restored_offer["is_weight_locked"] is True
    assert restored_offer["sync_status"] == SyncStatus.PENDING_UPDATE.value
    assert restored_offer["weight"] == pytest.approx(100 / 3, abs=0.01)
    assert _find_offer(restored_data, 11)["weight"] == pytest.approx(100 / 3, abs=0.01)
    assert _find_offer(restored_data, 12)["weight"] == pytest.approx(100 / 3, abs=0.01)


async def test_remove_unpublished_offer_deletes_locally(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    added = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 11},
    )
    new_offer = _find_offer(added.json(), 11)

    response = await client.delete(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{new_offer['id']}"
    )

    assert response.status_code == 200
    data = response.json()
    offers = _find_offer_stream(data)["offers"]
    assert [offer["keitaro_offer_id"] for offer in offers] == [10]
    assert offers[0]["weight"] == 100.0


async def test_pin_preserves_weight_during_redistribution(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    data = (await client.get(f"/campaigns/{campaign.id}/streams")).json()
    stream = _find_offer_stream(data)
    first = stream["offers"][0]

    await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 11},
    )
    pinned = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{first['id']}/pin"
    )
    assert pinned.status_code == 200
    assert _find_offer(pinned.json(), 10)["weight"] == 50.0

    third = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 12},
    )
    assert third.status_code == 200
    third_data = third.json()
    assert _find_offer(third_data, 10)["weight"] == 50.0
    assert _find_offer(third_data, 11)["weight"] == 25.0
    assert _find_offer(third_data, 12)["weight"] == 25.0

    unpinned = await client.delete(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{first['id']}/pin"
    )
    assert unpinned.status_code == 200
    weights = [offer["weight"] for offer in _find_offer_stream(unpinned.json())["offers"]]
    assert weights == pytest.approx([33.3334, 33.3333, 33.3333])


async def test_cancel_restores_synced_state(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 11},
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/cancel")

    assert response.status_code == 200
    data = response.json()
    offers = _find_offer_stream(data)["offers"]
    assert [offer["keitaro_offer_id"] for offer in offers] == [10]
    assert offers[0]["weight"] == 100.0
    assert offers[0]["sync_status"] == SyncStatus.SYNCED.value
    assert data["has_pending_changes"] is False
    assert fake_keitaro.create_stream_calls == []
    assert fake_keitaro.update_stream_calls == []


async def test_cancel_unknown_status_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    test_session_factory: async_sessionmaker[AsyncSession],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    offer_id = uuid.UUID(stream["offers"][0]["id"])
    async with test_session_factory() as session:
        offer = await session.get(StreamOffer, offer_id)
        assert offer is not None
        offer.sync_status = SyncStatus.UNKNOWN.value
        await session.commit()

    response = await client.post(f"/campaigns/{campaign.id}/streams/cancel")

    assert response.status_code == 409


async def test_available_offers_excludes_attached(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_offer_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _find_offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    fake_keitaro.offers = [
        keitaro_offer_factory(10, name="Attached"),
        keitaro_offer_factory(11, name="Available One"),
        keitaro_offer_factory(12, name="Available Two"),
    ]

    response = await client.get(f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/available")

    assert response.status_code == 200
    assert [offer["id"] for offer in response.json()] == [11, 12]
    assert fake_keitaro.get_offers_calls == 1


async def test_stream_not_found(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)

    response = await client.get(f"/campaigns/{campaign.id}/streams/{uuid.uuid4()}/offers")

    assert response.status_code == 404


async def test_add_offer_to_geo_stream_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    data = (await client.get(f"/campaigns/{campaign.id}/streams")).json()
    geo_stream = next(stream for stream in data["streams"] if stream["kind"] == "geo")

    response = await client.post(
        f"/campaigns/{campaign.id}/streams/{geo_stream['id']}/offers",
        json={"keitaro_offer_id": 11},
    )

    assert response.status_code == 409


async def test_geo_stream_unique_geo_constraint(
    override_campaign_db: None,
    test_session_factory: async_sessionmaker[AsyncSession],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    from sqlalchemy.exc import IntegrityError

    from app.models import Stream
    from app.models.enums import StreamKind

    campaign = await campaign_factory()
    async with test_session_factory() as session:
        session.add(
            Stream(
                id=uuid.uuid4(),
                campaign_id=campaign.id,
                name="Second Geo",
                kind=StreamKind.GEO.value,
                keitaro_type="regular",
                stream_schema="redirect",
                action_type="http",
                action_payload="https://google.com",
                geo_code="AU",
                filters=[],
                sync_status=SyncStatus.PENDING_CREATE.value,
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_geo_stream_same_geo_allowed_across_campaigns(
    test_session_factory: async_sessionmaker[AsyncSession],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Разрешать одинаковый GEO в Geo Stream разных кампаний."""
    first = await campaign_factory()
    second = await campaign_factory()

    async with test_session_factory() as session:
        result = await session.execute(select(Stream).where(Stream.kind == StreamKind.GEO.value))
        geo_streams = list(result.scalars().all())

    assert {stream.campaign_id for stream in geo_streams} == {first.id, second.id}
    assert all(stream.geo_code == "AU" for stream in geo_streams)


async def test_editor_mutations_require_published_campaign(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await campaign_factory()
    data = (await client.get(f"/campaigns/{campaign.id}/streams")).json()
    stream = _find_offer_stream(data)
    assert data["can_fetch"] is False
    assert data["can_cancel"] is False

    response = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers",
        json={"keitaro_offer_id": 11},
    )

    assert response.status_code == 409
