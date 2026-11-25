"""Сервис локального создания и получения кампаний."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.campaign import Campaign
from app.models.enums import (
    CampaignState,
    PublishStatus,
    StreamKind,
    SyncStatus,
)
from app.models.stream import Stream, StreamOffer
from app.schemas.campaign import CampaignCreateRequest
from app.services.campaign_errors import CampaignNotFoundError, CampaignStorageError

logger = logging.getLogger(__name__)

GEO_ACTION_PAYLOAD = "https://google.com"


class CampaignService:
    """Создавать и читать локальные кампании Adrobot."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_campaign(self, payload: CampaignCreateRequest) -> Campaign:
        """Создать кампанию, Geo Stream, Offer Stream и связь с офером."""
        campaign_id = uuid.uuid4()
        geo_stream_id = uuid.uuid4()
        offer_stream_id = uuid.uuid4()
        now = datetime.now(UTC)

        campaign = Campaign(
            id=campaign_id,
            alias=f"adrobot-{campaign_id.hex}",
            name=payload.name,
            domain_id=payload.domain_id,
            group_id=payload.group_id,
            traffic_source_id=payload.traffic_source_id,
            state=CampaignState.ACTIVE.value,
            publish_status=PublishStatus.DRAFT.value,
            created_at=now,
            updated_at=now,
        )
        geo_stream = Stream(
            id=geo_stream_id,
            campaign_id=campaign_id,
            name="Geo",
            kind=StreamKind.GEO.value,
            keitaro_type="regular",
            stream_schema="redirect",
            action_type="http",
            action_payload=GEO_ACTION_PAYLOAD,
            geo_code=payload.geo_code,
            filters=[
                {
                    "name": "country",
                    "mode": "accept",
                    "payload": [payload.geo_code],
                }
            ],
            sync_status=SyncStatus.PENDING_CREATE.value,
            created_at=now,
            updated_at=now,
        )
        offer_stream = Stream(
            id=offer_stream_id,
            campaign_id=campaign_id,
            name="Offers",
            kind=StreamKind.OFFER.value,
            keitaro_type="regular",
            stream_schema="landings",
            action_type="http",
            action_payload=None,
            geo_code=None,
            filters=[],
            sync_status=SyncStatus.PENDING_CREATE.value,
            created_at=now,
            updated_at=now,
        )
        stream_offer = StreamOffer(
            id=uuid.uuid4(),
            stream_id=offer_stream_id,
            keitaro_offer_id=payload.keitaro_offer_id,
            keitaro_offer_stream_id=None,
            name=payload.keitaro_offer_name,
            weight=Decimal("100"),
            is_weight_locked=False,
            is_archived=False,
            sync_status=SyncStatus.PENDING_CREATE.value,
            created_at=now,
            updated_at=now,
        )
        geo_stream.offers = []
        offer_stream.offers = [stream_offer]
        campaign.streams = [geo_stream, offer_stream]

        self._session.add(campaign)
        try:
            await self._session.commit()
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.exception("Не удалось сохранить кампанию id=%s", campaign_id)
            raise CampaignStorageError("Не удалось сохранить кампанию") from exc

        logger.info(
            "Создана локальная кампания id=%s alias=%s с потоками Geo и Offers",
            campaign.id,
            campaign.alias,
        )
        return await self.get_campaign(campaign.id)

    async def list_campaigns(self) -> list[Campaign]:
        """Получить список локальных кампаний."""
        try:
            async with self._session.begin():
                result = await self._session.execute(
                    select(Campaign).order_by(
                        Campaign.created_at.desc(),
                        Campaign.id,
                    )
                )
                return list(result.scalars().all())
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.exception("Не удалось получить список кампаний")
            raise CampaignStorageError("Не удалось получить список кампаний") from exc

    async def get_campaign(self, campaign_id: uuid.UUID) -> Campaign:
        """Получить кампанию с потоками и связанными офферами."""
        try:
            async with self._session.begin():
                result = await self._session.execute(
                    select(Campaign)
                    .options(selectinload(Campaign.streams).selectinload(Stream.offers))
                    .where(Campaign.id == campaign_id)
                )
                campaign = result.scalar_one_or_none()
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.exception("Не удалось получить кампанию id=%s", campaign_id)
            raise CampaignStorageError("Не удалось получить кампанию") from exc

        if campaign is None:
            raise CampaignNotFoundError(campaign_id)
        return campaign
