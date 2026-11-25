"""Тесты локального создания кампаний."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from app.models import Campaign
from app.models.enums import CampaignState, PublishStatus


async def test_create_campaign_locally(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Создавать кампанию локально и не обращаться к Keitaro."""
    response = await client.post("/campaigns", json=campaign_create_payload)

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test Campaign"
    assert "geo_code" not in data
    assert "keitaro_offer_id" not in data
    assert data["domain_id"] == 1
    assert data["group_id"] == 2
    assert data["traffic_source_id"] == 3
    assert data["state"] == CampaignState.ACTIVE.value
    assert data["publish_status"] == PublishStatus.DRAFT.value
    assert data["keitaro_campaign_id"] is None
    assert data["published_at"] is None
    assert data["alias"].startswith("adrobot-")
    assert len(data["alias"]) == len("adrobot-") + 32
    assert fake_keitaro.create_calls == []
    assert fake_keitaro.create_stream_calls == []

    streams = {stream["kind"]: stream for stream in data["streams"]}
    assert set(streams) == {"geo", "offer"}

    geo = streams["geo"]
    assert geo["name"] == "Geo"
    assert geo["geo_code"] == "AU"
    assert geo["schema"] == "redirect"
    assert geo["action_payload"] == "https://google.com"
    assert geo["sync_status"] == "pending_create"
    assert geo["keitaro_stream_id"] is None
    assert geo["offers"] == []

    offer_stream = streams["offer"]
    assert offer_stream["name"] == "Offers"
    assert offer_stream["schema"] == "landings"
    assert offer_stream["sync_status"] == "pending_create"
    assert offer_stream["keitaro_stream_id"] is None
    assert len(offer_stream["offers"]) == 1
    offer = offer_stream["offers"][0]
    assert offer["keitaro_offer_id"] == 10
    assert offer["name"] == "Test Offer"
    assert offer["weight"] == 100.0
    assert offer["is_weight_locked"] is False
    assert offer["is_archived"] is False
    assert offer["sync_status"] == "pending_create"
    assert offer["keitaro_offer_stream_id"] is None

    stored = await campaign_reader(uuid.UUID(data["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.DRAFT.value
    assert stored.state == CampaignState.ACTIVE.value
    assert len(stored.streams) == 2
    stored_offer = next(
        offer for stream in stored.streams if stream.kind == "offer" for offer in stream.offers
    )
    assert stored_offer.name == "Test Offer"


async def test_create_campaign_accepts_lowercase_geo_and_normalizes_name(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_create_payload: dict[str, Any],
) -> None:
    """Принимать GEO в нижнем регистре и обрезать имя."""
    payload = {
        **campaign_create_payload,
        "name": "  My Campaign  ",
        "geo_code": " au ",
    }

    response = await client.post("/campaigns", json=payload)

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "My Campaign"
    assert "geo_code" not in data
    assert data["streams"][0]["geo_code"] == "AU"


async def test_create_campaign_without_offer_name(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_create_payload: dict[str, Any],
) -> None:
    """Не требовать имя Offer и сохранять None, если оно не передано."""
    payload = {
        key: value for key, value in campaign_create_payload.items() if key != "keitaro_offer_name"
    }

    response = await client.post("/campaigns", json=payload)

    assert response.status_code == 201
    streams = {stream["kind"]: stream for stream in response.json()["streams"]}
    assert streams["offer"]["offers"][0]["name"] is None


async def test_create_campaign_generates_unique_aliases(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_create_payload: dict[str, Any],
) -> None:
    """Генерировать уникальный alias для каждой кампании."""
    first = await client.post("/campaigns", json=campaign_create_payload)
    second = await client.post("/campaigns", json=campaign_create_payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["alias"] != second.json()["alias"]


async def test_get_campaign(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_create_payload: dict[str, Any],
) -> None:
    """Возвращать созданную кампанию и 404 для отсутствующей."""
    created = await client.post("/campaigns", json=campaign_create_payload)
    assert created.status_code == 201
    campaign_id = created.json()["id"]

    response = await client.get(f"/campaigns/{campaign_id}")

    assert response.status_code == 200
    assert response.json()["id"] == campaign_id
    assert len(response.json()["streams"]) == 2

    missing = await client.get(f"/campaigns/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert "detail" in missing.json()


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "   "},
        {"geo_code": "Australia"},
        {"geo_code": "A1"},
        {"geo_code": "АU"},
        {"geo_code": "ZZ"},
        {"keitaro_offer_id": 0},
        {"domain_id": -1},
        {"group_id": 0},
        {"traffic_source_id": -5},
        {"group_id": "2"},
        {"keitaro_offer_name": "   "},
        {"keitaro_offer_name": "x" * 256},
    ],
)
async def test_create_campaign_validation(
    client: httpx.AsyncClient,
    override_db_session: Callable[[Any], None],
    healthy_session: Any,
    campaign_create_payload: dict[str, Any],
    overrides: dict[str, Any],
) -> None:
    """Отклонять некорректные входные данные."""
    override_db_session(healthy_session)
    payload = {**campaign_create_payload, **overrides}

    response = await client.post("/campaigns", json=payload)

    assert response.status_code == 422


async def test_create_campaign_rejects_unknown_field(
    client: httpx.AsyncClient,
    override_db_session: Callable[[Any], None],
    healthy_session: Any,
    campaign_create_payload: dict[str, Any],
) -> None:
    """Запрещать неизвестные поля в запросе создания кампании."""
    override_db_session(healthy_session)
    payload = {**campaign_create_payload, "unknown_field": 1}

    response = await client.post("/campaigns", json=payload)

    assert response.status_code == 422


async def test_create_campaign_requires_all_fields(
    client: httpx.AsyncClient,
    override_db_session: Callable[[Any], None],
    healthy_session: Any,
    campaign_create_payload: dict[str, Any],
) -> None:
    """Требовать все обязательные поля."""
    override_db_session(healthy_session)
    payload = {key: value for key, value in campaign_create_payload.items() if key != "domain_id"}

    response = await client.post("/campaigns", json=payload)

    assert response.status_code == 422
