"""Тесты полной публикации кампании и потоков в Keitaro."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from app.clients.keitaro_errors import (
    KeitaroHTTPError,
    KeitaroResponseError,
    KeitaroTimeoutError,
)
from app.clients.keitaro_schemas import KeitaroCampaign, KeitaroStream
from app.core.config import get_settings
from app.main import app
from app.models import Campaign
from app.models.enums import PublishStatus


async def create_campaign_via_api(
    client: httpx.AsyncClient,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Создать кампанию через API и вернуть ответ."""
    response = await client.post("/campaigns", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def configure_success(
    fake_keitaro: Any,
    alias: str | None,
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    *,
    campaign_id: int = 555,
    geo_stream_id: int = 1001,
    offer_stream_id: int = 1002,
    offer_link_id: int = 2001,
    offer_id: int = 10,
) -> None:
    """Настроить успешные ответы Keitaro для кампании и двух потоков."""
    fake_keitaro.create_result = keitaro_campaign_factory(
        campaign_id,
        alias=alias or "remote-alias",
    )
    fake_keitaro.stream_results = {
        "Geo": keitaro_stream_factory(
            geo_stream_id,
            name="Geo",
            campaign_id=campaign_id,
            stream_schema="redirect",
            action_payload="https://google.com",
            filters=[
                {
                    "name": "country",
                    "mode": "accept",
                    "payload": ["AU"],
                }
            ],
        ),
        "Offers": keitaro_stream_factory(
            offer_stream_id,
            name="Offers",
            campaign_id=campaign_id,
            stream_schema="landings",
            action_payload=None,
            offers=[
                {
                    "id": offer_link_id,
                    "stream_id": offer_stream_id,
                    "offer_id": offer_id,
                    "state": "active",
                    "share": 100,
                }
            ],
        ),
    }


async def test_publish_campaign_success(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Опубликовать кампанию, Geo Stream и Offer Stream."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    configure_success(
        fake_keitaro,
        created["alias"],
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )

    response = await client.post(f"/campaigns/{created['id']}/publish")

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["publish_status"] == PublishStatus.PUBLISHED.value
    assert data["keitaro_campaign_id"] == 555
    assert data["published_at"] is not None

    streams = {stream["kind"]: stream for stream in data["streams"]}
    geo = streams["geo"]
    offer_stream = streams["offer"]
    assert geo["keitaro_stream_id"] == 1001
    assert geo["sync_status"] == "synced"
    assert offer_stream["keitaro_stream_id"] == 1002
    assert offer_stream["sync_status"] == "synced"
    offer = offer_stream["offers"][0]
    assert offer["keitaro_offer_stream_id"] == 2001
    assert offer["sync_status"] == "synced"

    assert len(fake_keitaro.create_calls) == 1
    campaign_call = fake_keitaro.create_calls[0]
    assert campaign_call.alias == created["alias"]
    assert campaign_call.name == created["name"]
    assert campaign_call.domain_id == created["domain_id"]
    assert campaign_call.group_id == str(created["group_id"])
    assert campaign_call.traffic_source_id == created["traffic_source_id"]

    assert [call.name for call in fake_keitaro.create_stream_calls] == [
        "Geo",
        "Offers",
    ]
    geo_call = fake_keitaro.create_stream_calls[0]
    assert geo_call.campaign_id == 555
    assert geo_call.stream_schema == "redirect"
    assert geo_call.action_payload == "https://google.com"
    assert geo_call.filters[0].name == "country"
    assert geo_call.filters[0].payload == ["AU"]
    assert geo_call.offers == []

    offer_call = fake_keitaro.create_stream_calls[1]
    assert offer_call.campaign_id == 555
    assert offer_call.stream_schema == "landings"
    assert offer_call.offers[0].offer_id == 10
    assert offer_call.offers[0].share == 100
    assert offer_call.offers[0].state == "active"

    stored = await campaign_reader(uuid.UUID(created["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLISHED.value
    assert stored.keitaro_campaign_id == 555
    assert {stream.sync_status for stream in stored.streams} == {"synced"}


async def test_publish_offer_stream_fallback_update(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
) -> None:
    """Добавить Offer через PUT, если POST /streams не вернул связь Offer."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    configure_success(
        fake_keitaro,
        created["alias"],
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )
    fake_keitaro.stream_results["Offers"] = keitaro_stream_factory(
        1002,
        name="Offers",
        campaign_id=555,
        stream_schema="landings",
        action_payload=None,
        offers=[],
    )
    fake_keitaro.update_stream_results[1002] = keitaro_stream_factory(
        1002,
        name="Offers",
        campaign_id=555,
        stream_schema="landings",
        action_payload=None,
        offers=[
            {
                "id": 2001,
                "stream_id": 1002,
                "offer_id": 10,
                "state": "active",
                "share": 100,
            }
        ],
    )

    response = await client.post(f"/campaigns/{created['id']}/publish")

    assert response.status_code == 200, response.text
    data = response.json()
    offer_stream = {s["kind"]: s for s in data["streams"]}["offer"]
    assert offer_stream["offers"][0]["keitaro_offer_stream_id"] == 2001
    assert offer_stream["offers"][0]["sync_status"] == "synced"
    assert len(fake_keitaro.update_stream_calls) == 1
    assert fake_keitaro.update_stream_calls[0][0] == 1002
    assert fake_keitaro.update_stream_calls[0][1].offers[0].offer_id == 10


async def test_publish_already_published_does_not_create_duplicate(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
) -> None:
    """Не публиковать повторно полностью опубликованный набор."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    configure_success(
        fake_keitaro,
        created["alias"],
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )
    first = await client.post(f"/campaigns/{created['id']}/publish")
    assert first.status_code == 200

    second = await client.post(f"/campaigns/{created['id']}/publish")

    assert second.status_code == 409
    assert second.json()["publish_status"] == PublishStatus.PUBLISHED.value
    assert len(fake_keitaro.create_calls) == 1
    assert len(fake_keitaro.create_stream_calls) == 2


async def test_publish_in_progress_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Не запускать публикацию, если она уже выполняется."""
    campaign = await campaign_factory(publish_status=PublishStatus.PUBLISHING.value)

    response = await client.post(f"/campaigns/{campaign.id}/publish")

    assert response.status_code == 409
    assert response.json()["publish_status"] == PublishStatus.PUBLISHING.value
    assert fake_keitaro.create_calls == []
    assert fake_keitaro.create_stream_calls == []


async def test_publish_unknown_reconciles_and_continues(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
) -> None:
    """При неизвестном результате сначала проверить, затем опубликовать."""
    campaign = await campaign_factory(
        alias="adrobot-unknown-retry",
        publish_status=PublishStatus.PUBLICATION_UNKNOWN.value,
    )
    configure_success(
        fake_keitaro,
        campaign.alias,
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )

    response = await client.post(f"/campaigns/{campaign.id}/publish")

    assert response.status_code == 200, response.text
    assert response.json()["publish_status"] == PublishStatus.PUBLISHED.value
    assert fake_keitaro.get_campaigns_calls == [(0, 100)]
    assert len(fake_keitaro.create_calls) == 1
    assert len(fake_keitaro.create_stream_calls) == 2


async def test_publish_failed_campaign_is_retryable(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
) -> None:
    """Разрешать повторную публикацию после подтверждённой ошибки."""
    campaign = await campaign_factory(
        alias="adrobot-retry",
        publish_status=PublishStatus.PUBLICATION_FAILED.value,
    )
    configure_success(
        fake_keitaro,
        campaign.alias,
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )

    response = await client.post(f"/campaigns/{campaign.id}/publish")

    assert response.status_code == 200
    assert response.json()["publish_status"] == PublishStatus.PUBLISHED.value
    assert len(fake_keitaro.create_calls) == 1
    assert len(fake_keitaro.create_stream_calls) == 2


async def test_publish_partial_stream_failure_and_retry(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Сохранять успешный поток и повторять только неуспешный."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    configure_success(
        fake_keitaro,
        created["alias"],
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )
    fake_keitaro.stream_errors["Offers"] = KeitaroHTTPError(
        "Keitaro API вернул HTTP 500",
        method="POST",
        path="/streams",
        status_code=500,
        error_message="Internal error",
    )

    first = await client.post(f"/campaigns/{created['id']}/publish")

    assert first.status_code == 502
    assert first.json()["publish_status"] == PublishStatus.PUBLICATION_FAILED.value
    stored = await campaign_reader(uuid.UUID(created["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_FAILED.value
    assert stored.keitaro_campaign_id == 555
    streams = {stream.kind: stream for stream in stored.streams}
    assert streams["geo"].sync_status == "synced"
    assert streams["geo"].keitaro_stream_id == 1001
    assert streams["offer"].sync_status == "failed"
    assert streams["offer"].offers[0].sync_status == "failed"
    assert len(fake_keitaro.create_calls) == 1
    assert [call.name for call in fake_keitaro.create_stream_calls] == [
        "Geo",
        "Offers",
    ]

    fake_keitaro.stream_errors.clear()
    retry = await client.post(f"/campaigns/{created['id']}/publish")

    assert retry.status_code == 200, retry.text
    assert retry.json()["publish_status"] == PublishStatus.PUBLISHED.value
    assert len(fake_keitaro.create_calls) == 1
    assert [call.name for call in fake_keitaro.create_stream_calls] == [
        "Geo",
        "Offers",
        "Offers",
    ]


async def test_publish_confirmed_campaign_error(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Не создавать потоки, если кампания отклонена Keitaro."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    fake_keitaro.create_error = KeitaroHTTPError(
        "Keitaro API вернул HTTP 401",
        method="POST",
        path="/campaigns",
        status_code=401,
        error_message="Access denied",
    )

    response = await client.post(f"/campaigns/{created['id']}/publish")

    assert response.status_code == 502
    body = response.json()
    assert body["publish_status"] == PublishStatus.PUBLICATION_FAILED.value
    assert "HTTP 401" in body["detail"]
    assert "Access denied" in body["detail"]
    stored = await campaign_reader(uuid.UUID(created["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_FAILED.value
    assert stored.keitaro_campaign_id is None
    assert all(stream.sync_status == "pending_create" for stream in stored.streams)
    assert len(fake_keitaro.create_calls) == 1
    assert fake_keitaro.create_stream_calls == []


async def test_publish_campaign_timeout_sets_unknown(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """При таймауте создания кампании не создавать потоки."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    fake_keitaro.create_error = KeitaroTimeoutError(
        "timeout",
        method="POST",
        path="/campaigns",
        unknown_outcome=True,
    )

    response = await client.post(f"/campaigns/{created['id']}/publish")

    assert response.status_code == 504
    assert response.json()["publish_status"] == (PublishStatus.PUBLICATION_UNKNOWN.value)
    stored = await campaign_reader(uuid.UUID(created["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value
    assert stored.keitaro_campaign_id is None
    assert fake_keitaro.create_stream_calls == []


async def test_publish_stream_timeout_sets_unknown(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """При таймауте потока сохранять успешный поток и общий unknown."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    configure_success(
        fake_keitaro,
        created["alias"],
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )
    fake_keitaro.stream_errors["Offers"] = KeitaroTimeoutError(
        "timeout",
        method="POST",
        path="/streams",
        unknown_outcome=True,
    )

    response = await client.post(f"/campaigns/{created['id']}/publish")

    assert response.status_code == 504
    assert response.json()["publish_status"] == (PublishStatus.PUBLICATION_UNKNOWN.value)
    stored = await campaign_reader(uuid.UUID(created["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value
    streams = {stream.kind: stream for stream in stored.streams}
    assert streams["geo"].sync_status == "synced"
    assert streams["offer"].sync_status == "unknown"
    assert streams["offer"].offers[0].sync_status == "unknown"
    assert [call.name for call in fake_keitaro.create_stream_calls] == [
        "Geo",
        "Offers",
    ]


async def test_publish_stream_invalid_response_sets_unknown(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """При некорректном ответе потока сохранять unknown."""
    created = await create_campaign_via_api(client, campaign_create_payload)
    configure_success(
        fake_keitaro,
        created["alias"],
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )
    fake_keitaro.stream_errors["Offers"] = KeitaroResponseError(
        "invalid response",
        method="POST",
        path="/streams",
        unknown_outcome=True,
    )

    response = await client.post(f"/campaigns/{created['id']}/publish")

    assert response.status_code == 502
    assert response.json()["publish_status"] == (PublishStatus.PUBLICATION_UNKNOWN.value)
    stored = await campaign_reader(uuid.UUID(created["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value


async def test_publish_campaign_save_failure_keeps_publishing(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Не терять факт создания кампании в Keitaro при ошибке сохранения."""
    caplog.set_level(
        logging.ERROR,
        logger="app.services.campaign_publishing_service",
    )
    created = await create_campaign_via_api(client, campaign_create_payload)
    await campaign_factory(keitaro_campaign_id=777)
    fake_keitaro.create_result = keitaro_campaign_factory(
        777,
        alias=created["alias"],
    )

    response = await client.post(f"/campaigns/{created['id']}/publish")

    assert response.status_code == 500
    assert response.json()["publish_status"] == PublishStatus.PUBLISHING.value
    stored = await campaign_reader(uuid.UUID(created["id"]))
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLISHING.value
    assert stored.keitaro_campaign_id is None
    assert fake_keitaro.create_stream_calls == []
    assert created["alias"] in caplog.text
    assert "777" in caplog.text


async def test_publish_archived_campaign_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Не публиковать архивированную кампанию."""
    campaign = await campaign_factory(state="archived")

    response = await client.post(f"/campaigns/{campaign.id}/publish")

    assert response.status_code == 409
    assert fake_keitaro.create_calls == []
    assert fake_keitaro.create_stream_calls == []


async def test_publish_missing_campaign(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
) -> None:
    """Возвращать 404 для отсутствующей кампании."""
    response = await client.post(f"/campaigns/{uuid.uuid4()}/publish")

    assert response.status_code == 404
    assert fake_keitaro.create_calls == []
    assert fake_keitaro.create_stream_calls == []


async def test_publish_without_keitaro_configuration(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Возвращать 503, если Keitaro не настроен."""
    app.state.keitaro_client = None
    campaign = await campaign_factory()

    response = await client.post(f"/campaigns/{campaign.id}/publish")

    assert response.status_code == 503
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.DRAFT.value


async def test_create_campaign_auto_publish_success(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """При CAMPAIGN_AUTO_PUBLISH=true публиковать сразу после создания."""
    settings = get_settings()
    monkeypatch.setattr(settings, "campaign_auto_publish", True)
    configure_success(
        fake_keitaro,
        None,
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )

    response = await client.post("/campaigns", json=campaign_create_payload)

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["publish_status"] == PublishStatus.PUBLISHED.value
    assert data["keitaro_campaign_id"] == 555
    assert len(fake_keitaro.create_calls) == 1
    assert len(fake_keitaro.create_stream_calls) == 2


async def test_create_campaign_auto_publish_failure_returns_campaign(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_create_payload: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """При ошибке автопубликации возвращать созданную кампанию со статусом."""
    settings = get_settings()
    monkeypatch.setattr(settings, "campaign_auto_publish", True)
    fake_keitaro.create_error = KeitaroHTTPError(
        "Keitaro API вернул HTTP 401",
        method="POST",
        path="/campaigns",
        status_code=401,
        error_message="Access denied",
    )

    response = await client.post("/campaigns", json=campaign_create_payload)

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["publish_status"] == PublishStatus.PUBLICATION_FAILED.value
    assert data["keitaro_campaign_id"] is None
    assert len(fake_keitaro.create_calls) == 1
    assert fake_keitaro.create_stream_calls == []
