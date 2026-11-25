"""Тесты проверки результата публикации кампании и потоков."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from app.clients.keitaro_errors import KeitaroHTTPError, KeitaroTimeoutError
from app.clients.keitaro_schemas import KeitaroCampaign, KeitaroStream
from app.models import Campaign
from app.models.enums import PublishStatus


def configure_remote_success(
    fake_keitaro: Any,
    campaign_alias: str,
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    *,
    campaign_id: int = 555,
    offer_link_id: int = 2001,
    offer_id: int = 10,
) -> None:
    """Настроить успешные удалённые кампанию и два потока."""
    fake_keitaro.campaign_pages = [[keitaro_campaign_factory(campaign_id, alias=campaign_alias)]]
    fake_keitaro.campaign_streams = [
        keitaro_stream_factory(
            1001,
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
        keitaro_stream_factory(
            1002,
            name="Offers",
            campaign_id=campaign_id,
            stream_schema="landings",
            action_payload=None,
            offers=[
                {
                    "id": offer_link_id,
                    "stream_id": 1002,
                    "offer_id": offer_id,
                    "state": "active",
                    "share": 100,
                }
            ],
        ),
    ]


async def test_reconcile_finds_campaign_and_streams(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Найти кампанию и оба потока, сохранить удалённые идентификаторы."""
    campaign = await campaign_factory(
        alias="adrobot-reconcile",
        publish_status=PublishStatus.PUBLICATION_UNKNOWN.value,
    )
    configure_remote_success(
        fake_keitaro,
        campaign.alias,
        keitaro_campaign_factory,
        keitaro_stream_factory,
    )

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["publish_status"] == PublishStatus.PUBLISHED.value
    assert data["keitaro_campaign_id"] == 555
    assert data["published_at"] is not None
    streams = {stream["kind"]: stream for stream in data["streams"]}
    assert streams["geo"]["keitaro_stream_id"] == 1001
    assert streams["offer"]["keitaro_stream_id"] == 1002
    assert streams["offer"]["offers"][0]["keitaro_offer_stream_id"] == 2001
    assert fake_keitaro.get_campaigns_calls == [(0, 100)]
    assert fake_keitaro.get_campaign_streams_calls == [555]

    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLISHED.value
    assert stored.keitaro_campaign_id == 555
    assert {stream.sync_status for stream in stored.streams} == {"synced"}


async def test_reconcile_campaign_found_streams_missing(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Помечать потоки failed, если кампания есть, а потоков нет."""
    campaign = await campaign_factory(
        alias="adrobot-no-streams",
        publish_status=PublishStatus.PUBLICATION_UNKNOWN.value,
    )
    fake_keitaro.campaign_pages = [[keitaro_campaign_factory(555, alias=campaign.alias)]]
    fake_keitaro.campaign_streams = []

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 200
    assert response.json()["publish_status"] == (PublishStatus.PUBLICATION_FAILED.value)
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.keitaro_campaign_id == 555
    assert all(stream.sync_status == "failed" for stream in stored.streams)


async def test_reconcile_paginates_campaigns(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
) -> None:
    """Просматривать все страницы списка кампаний Keitaro."""
    campaign = await campaign_factory(
        alias="adrobot-target",
        publish_status=PublishStatus.PUBLICATION_UNKNOWN.value,
    )
    first_page = [keitaro_campaign_factory(index, alias=f"other-{index}") for index in range(100)]
    fake_keitaro.campaign_pages = [
        first_page,
        [keitaro_campaign_factory(1000, alias=campaign.alias)],
    ]
    fake_keitaro.campaign_streams = [
        keitaro_stream_factory(
            1001,
            name="Geo",
            campaign_id=1000,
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
        keitaro_stream_factory(
            1002,
            name="Offers",
            campaign_id=1000,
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
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 200
    assert response.json()["publish_status"] == PublishStatus.PUBLISHED.value
    assert response.json()["keitaro_campaign_id"] == 1000
    assert fake_keitaro.get_campaigns_calls == [(0, 100), (100, 100)]


async def test_reconcile_multiple_campaigns_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Не выбирать кампанию автоматически при нескольких совпадениях."""
    campaign = await campaign_factory(
        alias="adrobot-duplicate",
        publish_status=PublishStatus.PUBLICATION_UNKNOWN.value,
    )
    fake_keitaro.campaign_pages = [
        [
            keitaro_campaign_factory(1, alias="adrobot-duplicate"),
            keitaro_campaign_factory(2, alias="adrobot-duplicate"),
        ]
    ]

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 409
    assert "несколько" in response.json()["detail"].lower()
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value


async def test_reconcile_multiple_streams_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Не выбирать поток автоматически при нескольких совпадениях."""
    campaign = await campaign_factory(
        alias="adrobot-duplicate-streams",
        publish_status=PublishStatus.PUBLICATION_UNKNOWN.value,
    )
    fake_keitaro.campaign_pages = [[keitaro_campaign_factory(555, alias=campaign.alias)]]
    geo_filter = [{"name": "country", "mode": "accept", "payload": ["AU"]}]
    fake_keitaro.campaign_streams = [
        keitaro_stream_factory(
            1,
            name="Geo 1",
            campaign_id=555,
            filters=geo_filter,
        ),
        keitaro_stream_factory(
            2,
            name="Geo 2",
            campaign_id=555,
            filters=geo_filter,
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 409
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value


async def test_reconcile_campaign_error_keeps_status(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Не менять статус при ошибке списка кампаний."""
    campaign = await campaign_factory(publish_status=PublishStatus.PUBLICATION_UNKNOWN.value)
    fake_keitaro.get_campaigns_error = KeitaroHTTPError(
        "Keitaro error",
        method="GET",
        path="/campaigns",
        status_code=500,
        error_message="Internal error",
    )

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 502
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value


async def test_reconcile_streams_error_keeps_status_but_saves_campaign_id(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Сохранить ID кампании, но не менять статус при ошибке потоков."""
    campaign = await campaign_factory(
        alias="adrobot-streams-error",
        publish_status=PublishStatus.PUBLICATION_UNKNOWN.value,
    )
    fake_keitaro.campaign_pages = [[keitaro_campaign_factory(555, alias=campaign.alias)]]
    fake_keitaro.get_campaign_streams_error = KeitaroHTTPError(
        "Keitaro error",
        method="GET",
        path="/campaigns/555/streams",
        status_code=500,
        error_message="Internal error",
    )

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 502
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value
    assert stored.keitaro_campaign_id == 555


async def test_reconcile_timeout_keeps_status(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Не менять статус при таймауте проверки."""
    campaign = await campaign_factory(publish_status=PublishStatus.PUBLICATION_UNKNOWN.value)
    fake_keitaro.get_campaigns_error = KeitaroTimeoutError(
        "timeout",
        method="GET",
        path="/campaigns",
        unknown_outcome=False,
    )

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 504
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value


async def test_reconcile_published_is_idempotent(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Возвращать опубликованную кампанию без запросов в Keitaro."""
    campaign = await campaign_factory(
        publish_status=PublishStatus.PUBLISHED.value,
        keitaro_campaign_id=55,
    )

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 200
    assert response.json()["publish_status"] == PublishStatus.PUBLISHED.value
    assert fake_keitaro.get_campaigns_calls == []
    assert fake_keitaro.get_campaign_streams_calls == []


async def test_reconcile_draft_conflict(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Не выполнять проверку для ещё не публиковавшейся кампании."""
    campaign = await campaign_factory()

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 409
    assert response.json()["publish_status"] == PublishStatus.DRAFT.value
    assert fake_keitaro.get_campaigns_calls == []


async def test_reconcile_failed_campaign_can_find_match(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_stream_factory: Callable[..., KeitaroStream],
) -> None:
    """Восстанавливать published, если кампания и потоки всё же найдены."""
    campaign = await campaign_factory(
        alias="adrobot-failed-found",
        publish_status=PublishStatus.PUBLICATION_FAILED.value,
        keitaro_campaign_id=555,
    )
    fake_keitaro.campaign_streams = [
        keitaro_stream_factory(
            1001,
            name="Geo",
            campaign_id=555,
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
        keitaro_stream_factory(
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
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 200
    assert response.json()["publish_status"] == PublishStatus.PUBLISHED.value
    assert fake_keitaro.get_campaigns_calls == []


async def test_reconcile_publishing_campaign_can_find_match(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_stream_factory: Callable[..., KeitaroStream],
) -> None:
    """Восстанавливать зависшую публикацию через проверку."""
    campaign = await campaign_factory(
        alias="adrobot-stuck",
        publish_status=PublishStatus.PUBLISHING.value,
        keitaro_campaign_id=555,
    )
    fake_keitaro.campaign_streams = [
        keitaro_stream_factory(
            1001,
            name="Geo",
            campaign_id=555,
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
        keitaro_stream_factory(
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
        ),
    ]

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 200
    assert response.json()["publish_status"] == PublishStatus.PUBLISHED.value


async def test_reconcile_incomplete_list_keeps_status(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Не считать отсутствие подтверждённым при неполном списке."""
    monkeypatch.setattr(
        "app.services.campaign_publishing_service.RECONCILE_MAX_PAGES",
        1,
    )
    campaign = await campaign_factory(publish_status=PublishStatus.PUBLICATION_UNKNOWN.value)
    fake_keitaro.campaign_pages = [
        [keitaro_campaign_factory(index, alias=f"other-{index}") for index in range(100)]
    ]

    response = await client.post(f"/campaigns/{campaign.id}/reconcile")

    assert response.status_code == 502
    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value


async def test_reconcile_missing_campaign(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    override_keitaro: None,
    fake_keitaro: Any,
) -> None:
    """Возвращать 404 для отсутствующей кампании."""
    response = await client.post(f"/campaigns/{uuid.uuid4()}/reconcile")

    assert response.status_code == 404
    assert fake_keitaro.get_campaigns_calls == []
    assert fake_keitaro.get_campaign_streams_calls == []
