"""Тесты Cancel неопубликованных изменений."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Campaign, StreamOffer
from app.models.enums import PublishStatus, SyncStatus


def _offer_stream(data: dict[str, Any]) -> dict[str, Any]:
    return next(stream for stream in data["streams"] if stream["kind"] == "offer")


async def _published_campaign(
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> Campaign:
    return await campaign_factory(
        publish_status=PublishStatus.PUBLISHED.value,
        keitaro_campaign_id=777,
        stream_status=SyncStatus.SYNCED.value,
        geo_keitaro_stream_id=100,
        offer_keitaro_stream_id=101,
        offer_keitaro_offer_stream_id=501,
    )


async def test_cancel_restores_removed_offer(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    offer_id = stream["offers"][0]["id"]
    await client.delete(f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{offer_id}")

    response = await client.post(f"/campaigns/{campaign.id}/streams/cancel")

    assert response.status_code == 200
    data = response.json()
    offer = _offer_stream(data)["offers"][0]
    assert offer["is_archived"] is False
    assert offer["weight"] == 100.0
    assert offer["sync_status"] == "synced"
    assert data["has_pending_changes"] is False
    assert fake_keitaro.update_stream_calls == []


async def test_cancel_restores_brought_back_removed_offer(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    test_session_factory: async_sessionmaker[AsyncSession],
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
        offer.weight = Decimal("0")
        offer.is_archived = True
        offer.keitaro_offer_stream_id = None
        offer.sync_status = SyncStatus.REMOVED.value
        offer.synced_weight = Decimal("0")
        offer.synced_is_archived = True
        offer.synced_is_weight_locked = False
        offer.previous_weight = Decimal("100")
        await session.commit()

    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    restored = await client.post(
        f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{offer_id}/restore"
    )
    assert restored.status_code == 200
    assert _offer_stream(restored.json())["offers"][0]["sync_status"] == "pending_create"

    response = await client.post(f"/campaigns/{campaign.id}/streams/cancel")

    assert response.status_code == 200
    offer = _offer_stream(response.json())["offers"][0]
    assert offer["is_archived"] is True
    assert offer["weight"] == 0.0
    assert offer["sync_status"] == "removed"


async def test_cancel_restores_failed_weight_change(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    test_session_factory: async_sessionmaker[AsyncSession],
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
        offer.weight = Decimal("50")
        offer.sync_status = SyncStatus.FAILED.value
        await session.commit()

    response = await client.post(f"/campaigns/{campaign.id}/streams/cancel")

    assert response.status_code == 200
    offer = _offer_stream(response.json())["offers"][0]
    assert offer["weight"] == 100.0
    assert offer["sync_status"] == "synced"
