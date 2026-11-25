"""Тесты Push to KT."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clients.keitaro_errors import KeitaroHTTPError, KeitaroTimeoutError
from app.models import Campaign, Stream, StreamOffer
from app.models.enums import PublishStatus, SyncStatus


def _offer_stream(data: dict[str, Any]) -> dict[str, Any]:
    return next(stream for stream in data["streams"] if stream["kind"] == "offer")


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


async def _add_offer(
    client: httpx.AsyncClient,
    campaign_id: uuid.UUID,
    stream_id: str,
    offer_id: int,
) -> dict[str, Any]:
    response = await client.post(
        f"/campaigns/{campaign_id}/streams/{stream_id}/offers",
        json={"keitaro_offer_id": offer_id},
    )
    assert response.status_code == 200
    return response.json()


async def test_push_without_changes(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "no_changes"
    assert data["errors"] == []
    assert fake_keitaro.get_stream_calls == []
    assert fake_keitaro.update_stream_calls == []


async def test_push_add_offer(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    await _add_offer(client, campaign.id, stream["id"], 11)
    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
    )
    fake_keitaro.update_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[
            {"id": 501, "offer_id": 10, "share": 50, "state": "active"},
            {"id": 502, "offer_id": 11, "share": 50, "state": "active"},
        ],
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "success"
    offers = {offer["keitaro_offer_id"]: offer for offer in _offer_stream(data)["offers"]}
    assert offers[10]["weight"] == 50.0
    assert offers[10]["sync_status"] == "synced"
    assert offers[11]["weight"] == 50.0
    assert offers[11]["sync_status"] == "synced"
    assert offers[11]["keitaro_offer_stream_id"] == 502
    assert len(fake_keitaro.update_stream_calls) == 1
    payload = fake_keitaro.update_stream_calls[0][1]
    assert payload.offers is not None
    assert {(offer.offer_id, offer.share) for offer in payload.offers} == {(10, 50), (11, 50)}

    repeated = await client.post(f"/campaigns/{campaign.id}/streams/push")
    assert repeated.status_code == 200
    assert repeated.json()["result"] == "no_changes"
    assert len(fake_keitaro.update_stream_calls) == 1


async def test_push_remove_offer(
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
    await _add_offer(client, campaign.id, stream["id"], 11)
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    stored_stream = next(s for s in stored.streams if s.kind == "offer")
    offers = {offer.keitaro_offer_id: offer for offer in stored_stream.offers}
    await _mark_offers_synced(
        test_session_factory,
        [(offers[10].id, "50", 501), (offers[11].id, "50", 502)],
    )
    await client.delete(f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{offers[10].id}")
    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[
            {"id": 501, "offer_id": 10, "share": 50, "state": "active"},
            {"id": 502, "offer_id": 11, "share": 50, "state": "active"},
        ],
    )
    fake_keitaro.update_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[{"id": 502, "offer_id": 11, "share": 100, "state": "active"}],
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "success"
    offers = {offer["keitaro_offer_id"]: offer for offer in _offer_stream(data)["offers"]}
    assert offers[10]["sync_status"] == "removed"
    assert offers[10]["weight"] == 0.0
    assert offers[11]["weight"] == 100.0
    assert offers[11]["sync_status"] == "synced"
    payload = fake_keitaro.update_stream_calls[0][1]
    assert payload.offers is not None
    assert [(offer.offer_id, offer.share) for offer in payload.offers] == [(11, 100)]


async def test_push_external_weight_change_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    await _add_offer(client, campaign.id, stream["id"], 11)
    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[{"id": 501, "offer_id": 10, "share": 60, "state": "active"}],
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "failed"
    assert data["errors"][0]["code"] == "remote_conflict"
    assert fake_keitaro.update_stream_calls == []


async def test_push_remote_only_offer_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    await _add_offer(client, campaign.id, stream["id"], 11)
    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[
            {"id": 501, "offer_id": 10, "share": 100, "state": "active"},
            {"id": 502, "offer_id": 12, "share": 100, "state": "active"},
        ],
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "failed"
    assert data["errors"][0]["code"] == "remote_conflict"
    assert fake_keitaro.update_stream_calls == []


async def test_push_reconciles_unknown_offer_without_put(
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
    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "success"
    assert _offer_stream(data)["offers"][0]["sync_status"] == "synced"
    assert fake_keitaro.update_stream_calls == []


async def test_push_timeout_marks_unknown_and_does_not_retry_blindly(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    stream = _offer_stream((await client.get(f"/campaigns/{campaign.id}/streams")).json())
    await _add_offer(client, campaign.id, stream["id"], 11)
    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
    )
    fake_keitaro.update_stream_errors[101] = KeitaroTimeoutError(
        "timeout",
        method="PUT",
        path="/streams/101",
        unknown_outcome=True,
    )

    first = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert first.status_code == 200
    first_data = first.json()
    assert first_data["result"] == "failed"
    assert first_data["errors"][0]["code"] == "unknown"
    offers = {offer["keitaro_offer_id"]: offer for offer in _offer_stream(first_data)["offers"]}
    assert offers[10]["sync_status"] == "unknown"
    assert offers[11]["sync_status"] == "unknown"
    assert len(fake_keitaro.update_stream_calls) == 1

    fake_keitaro.update_stream_errors.clear()
    fake_keitaro.update_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[
            {"id": 501, "offer_id": 10, "share": 50, "state": "active"},
            {"id": 502, "offer_id": 11, "share": 50, "state": "active"},
        ],
    )

    second = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert second.status_code == 200
    second_data = second.json()
    assert second_data["result"] == "success"
    assert fake_keitaro.get_stream_calls == [101, 101]
    assert len(fake_keitaro.update_stream_calls) == 2


async def test_push_requires_published_campaign(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await campaign_factory()

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 409


async def test_push_partial_success(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_stream_factory: Callable[..., Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    campaign = await _published_campaign(campaign_factory)
    fake_keitaro.campaign_streams = [
        keitaro_stream_factory(
            100,
            name="Geo",
            campaign_id=777,
            stream_schema="redirect",
            action_type="http",
            action_payload="https://google.com",
            filters=[{"name": "country", "mode": "accept", "payload": ["AU"]}],
        ),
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
    fetched = await client.post(f"/campaigns/{campaign.id}/streams/fetch")
    assert fetched.status_code == 200
    streams = {stream["keitaro_stream_id"]: stream for stream in fetched.json()["streams"]}
    await _add_offer(client, campaign.id, streams[101]["id"], 11)
    await _add_offer(client, campaign.id, streams[102]["id"], 13)

    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[{"id": 501, "offer_id": 10, "share": 100, "state": "active"}],
    )
    fake_keitaro.get_stream_results[102] = _remote_offer_stream(
        keitaro_stream_factory,
        stream_id=102,
        offers=[{"id": 701, "offer_id": 12, "share": 100, "state": "active"}],
    )
    fake_keitaro.update_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[
            {"id": 501, "offer_id": 10, "share": 50, "state": "active"},
            {"id": 502, "offer_id": 11, "share": 50, "state": "active"},
        ],
    )
    fake_keitaro.update_stream_errors[102] = KeitaroHTTPError(
        "update failed",
        method="PUT",
        path="/streams/102",
        status_code=500,
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "partial"
    assert len(data["errors"]) == 1
    streams = {stream["keitaro_stream_id"]: stream for stream in data["streams"]}
    offers_101 = {offer["keitaro_offer_id"]: offer for offer in streams[101]["offers"]}
    offers_102 = {offer["keitaro_offer_id"]: offer for offer in streams[102]["offers"]}
    assert offers_101[10]["sync_status"] == "synced"
    assert offers_101[11]["sync_status"] == "synced"
    assert offers_102[12]["sync_status"] == "failed"
    assert offers_102[13]["sync_status"] == "failed"


async def test_push_creates_missing_stream(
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
        stream = await session.get(Stream, stored_stream.id)
        offer = await session.get(StreamOffer, offer_id)
        assert stream is not None
        assert offer is not None
        stream.keitaro_stream_id = None
        stream.sync_status = SyncStatus.PENDING_CREATE.value
        offer.keitaro_offer_stream_id = None
        offer.sync_status = SyncStatus.PENDING_CREATE.value
        offer.synced_weight = None
        offer.synced_is_archived = None
        offer.synced_is_weight_locked = None
        await session.commit()
    fake_keitaro.stream_results["Offers"] = _remote_offer_stream(
        keitaro_stream_factory,
        stream_id=201,
        offers=[{"id": 601, "offer_id": 10, "share": 100, "state": "active"}],
    )

    response = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "success"
    offer_stream = _offer_stream(data)
    assert offer_stream["keitaro_stream_id"] == 201
    assert offer_stream["offers"][0]["keitaro_offer_stream_id"] == 601
    assert offer_stream["offers"][0]["sync_status"] == "synced"
    assert [call.name for call in fake_keitaro.create_stream_calls] == ["Offers"]
    assert fake_keitaro.update_stream_calls == []


async def test_push_retries_failed_removal_after_verification(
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
    await _add_offer(client, campaign.id, stream["id"], 11)
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    stored_stream = next(s for s in stored.streams if s.kind == "offer")
    offers = {offer.keitaro_offer_id: offer for offer in stored_stream.offers}
    await _mark_offers_synced(
        test_session_factory,
        [(offers[10].id, "50", 501), (offers[11].id, "50", 502)],
    )
    await client.delete(f"/campaigns/{campaign.id}/streams/{stream['id']}/offers/{offers[10].id}")
    fake_keitaro.get_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[
            {"id": 501, "offer_id": 10, "share": 50, "state": "active"},
            {"id": 502, "offer_id": 11, "share": 50, "state": "active"},
        ],
    )
    fake_keitaro.update_stream_errors[101] = KeitaroHTTPError(
        "update failed",
        method="PUT",
        path="/streams/101",
        status_code=500,
    )

    first = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert first.status_code == 200
    first_data = first.json()
    assert first_data["result"] == "failed"
    offers_state = {
        offer["keitaro_offer_id"]: offer for offer in _offer_stream(first_data)["offers"]
    }
    assert offers_state[10]["sync_status"] == "failed"
    assert offers_state[11]["sync_status"] == "failed"

    fake_keitaro.update_stream_errors.clear()
    fake_keitaro.update_stream_results[101] = _remote_offer_stream(
        keitaro_stream_factory,
        offers=[{"id": 502, "offer_id": 11, "share": 100, "state": "active"}],
    )

    second = await client.post(f"/campaigns/{campaign.id}/streams/push")

    assert second.status_code == 200
    second_data = second.json()
    assert second_data["result"] == "success"
    offers_state = {
        offer["keitaro_offer_id"]: offer for offer in _offer_stream(second_data)["offers"]
    }
    assert offers_state[10]["sync_status"] == "removed"
    assert offers_state[11]["weight"] == 100.0
    assert offers_state[11]["sync_status"] == "synced"
    assert len(fake_keitaro.update_stream_calls) == 2
