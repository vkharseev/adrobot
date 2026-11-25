"""Маршруты Campaign Creator."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.dependencies import (
    get_campaign_creator_service,
    get_campaign_publishing_service,
    get_campaign_service,
)
from app.schemas.campaign import (
    CampaignCreateRequest,
    CampaignDetailsResponse,
    CampaignResponse,
)
from app.services.campaign_creator_service import CampaignCreatorService
from app.services.campaign_publishing_service import CampaignPublishingService
from app.services.campaign_service import CampaignService

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.post(
    "",
    response_model=CampaignDetailsResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать кампанию и стартовый набор",
)
async def create_campaign(
    payload: CampaignCreateRequest,
    service: Annotated[
        CampaignCreatorService,
        Depends(get_campaign_creator_service),
    ],
) -> CampaignDetailsResponse:
    """Создать кампанию, два потока и Offer, при необходимости опубликовать."""
    campaign = await service.create_campaign(payload)
    return CampaignDetailsResponse.model_validate(campaign)


@router.get(
    "",
    response_model=list[CampaignResponse],
    summary="Получить список кампаний",
)
async def list_campaigns(
    service: Annotated[CampaignService, Depends(get_campaign_service)],
) -> list[CampaignResponse]:
    """Получить локальные кампании без потоков и офферов."""
    campaigns = await service.list_campaigns()
    return [CampaignResponse.model_validate(campaign) for campaign in campaigns]


@router.get(
    "/{campaign_id}",
    response_model=CampaignDetailsResponse,
    summary="Получить кампанию",
)
async def get_campaign(
    campaign_id: UUID,
    service: Annotated[CampaignService, Depends(get_campaign_service)],
) -> CampaignDetailsResponse:
    """Получить локальную кампанию с потоками и офферами."""
    campaign = await service.get_campaign(campaign_id)
    return CampaignDetailsResponse.model_validate(campaign)


@router.post(
    "/{campaign_id}/publish",
    response_model=CampaignDetailsResponse,
    summary="Опубликовать кампанию и потоки в Keitaro",
)
async def publish_campaign(
    campaign_id: UUID,
    service: Annotated[
        CampaignPublishingService,
        Depends(get_campaign_publishing_service),
    ],
) -> CampaignDetailsResponse:
    """Опубликовать кампанию, Geo Stream и Offer Stream в Keitaro."""
    campaign = await service.publish_campaign(campaign_id)
    return CampaignDetailsResponse.model_validate(campaign)


@router.post(
    "/{campaign_id}/reconcile",
    response_model=CampaignDetailsResponse,
    summary="Проверить результат публикации",
)
async def reconcile_campaign(
    campaign_id: UUID,
    service: Annotated[
        CampaignPublishingService,
        Depends(get_campaign_publishing_service),
    ],
) -> CampaignDetailsResponse:
    """Проверить фактическое состояние кампании и потоков в Keitaro."""
    campaign = await service.reconcile_campaign(campaign_id)
    return CampaignDetailsResponse.model_validate(campaign)
