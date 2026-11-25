"""Общие запросы Campaign Editor."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.campaign import Campaign
from app.models.stream import Stream, StreamOffer
from app.services.campaign_errors import CampaignNotFoundError
from app.services.stream_errors import StreamNotFoundError, StreamOfferNotFoundError


async def select_campaign(
    session: AsyncSession,
    campaign_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Campaign:
    """Загрузить кампанию с потоками и Offers."""
    statement = (
        select(Campaign)
        .options(selectinload(Campaign.streams).selectinload(Stream.offers))
        .where(Campaign.id == campaign_id)
    )
    if for_update:
        statement = statement.with_for_update()
    result = await session.execute(statement)
    campaign = result.scalar_one_or_none()
    if campaign is None:
        raise CampaignNotFoundError(campaign_id)
    return campaign


def require_stream(campaign: Campaign, stream_id: uuid.UUID) -> Stream:
    """Найти поток кампании или вернуть доменную ошибку."""
    for stream in campaign.streams:
        if stream.id == stream_id:
            return stream
    raise StreamNotFoundError(campaign.id, stream_id)


def require_offer(stream: Stream, offer_link_id: uuid.UUID) -> StreamOffer:
    """Найти Offer потока или вернуть доменную ошибку."""
    for offer in stream.offers:
        if offer.id == offer_link_id:
            return offer
    raise StreamOfferNotFoundError(stream.id, offer_link_id)
