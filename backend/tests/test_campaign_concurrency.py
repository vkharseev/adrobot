"""Тесты защиты от параллельной публикации одной кампании."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clients.keitaro_schemas import KeitaroCampaign, KeitaroStream
from app.models import Campaign
from app.models.enums import PublishStatus
from app.services.campaign_errors import CampaignStateConflictError
from app.services.campaign_publishing_service import CampaignPublishingService


class BlockingKeitaroClient:
    """Клиент Keitaro, который приостанавливает создание кампании."""

    def __init__(
        self,
        result: KeitaroCampaign,
        stream_results: dict[str, KeitaroStream],
    ) -> None:
        self.result = result
        self.stream_results = stream_results
        self.create_calls: list[Any] = []
        self.create_stream_calls: list[Any] = []
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def create_campaign(self, payload: Any) -> KeitaroCampaign:
        """Зафиксировать вызов и дождаться разрешения."""
        self.create_calls.append(payload)
        self.started.set()
        await self.release.wait()
        return self.result

    async def create_stream(self, payload: Any) -> KeitaroStream:
        """Вернуть заранее заданный поток."""
        self.create_stream_calls.append(payload)
        return self.stream_results[payload.name]


async def test_parallel_publish_creates_campaign_once(
    test_session_factory: async_sessionmaker[AsyncSession],
    campaign_factory: Callable[..., Awaitable[Campaign]],
    keitaro_campaign_factory: Callable[..., KeitaroCampaign],
    keitaro_stream_factory: Callable[..., KeitaroStream],
    campaign_reader: Callable[[uuid.UUID], Awaitable[Campaign | None]],
) -> None:
    """Не создавать две кампании в Keitaro при параллельном Publish."""
    campaign = await campaign_factory(alias="adrobot-concurrent")
    stream_results = {
        "Geo": keitaro_stream_factory(
            1001,
            name="Geo",
            campaign_id=321,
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
            1002,
            name="Offers",
            campaign_id=321,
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
    }
    fake = BlockingKeitaroClient(
        keitaro_campaign_factory(321, alias=campaign.alias),
        stream_results,
    )

    async with (
        test_session_factory() as first_session,
        test_session_factory() as second_session,
    ):
        first_service = CampaignPublishingService(first_session, fake)  # type: ignore[arg-type]
        second_service = CampaignPublishingService(second_session, fake)  # type: ignore[arg-type]
        first_task = asyncio.create_task(first_service.publish_campaign(campaign.id))
        try:
            await asyncio.wait_for(fake.started.wait(), timeout=5)
            with pytest.raises(CampaignStateConflictError):
                await second_service.publish_campaign(campaign.id)
        finally:
            fake.release.set()
        published = await asyncio.wait_for(first_task, timeout=5)

    assert published.publish_status == PublishStatus.PUBLISHED.value
    assert len(fake.create_calls) == 1
    assert [call.name for call in fake.create_stream_calls] == ["Geo", "Offers"]

    stored = await campaign_reader(campaign.id)
    assert stored is not None
    assert stored.publish_status == PublishStatus.PUBLISHED.value
    assert stored.keitaro_campaign_id == 321
    assert {stream.sync_status for stream in stored.streams} == {"synced"}
