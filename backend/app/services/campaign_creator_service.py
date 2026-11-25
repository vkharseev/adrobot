"""Сервис создания кампании и опциональной автоматической публикации."""

from __future__ import annotations

import logging

from app.clients.keitaro_errors import KeitaroConfigurationError
from app.models.campaign import Campaign
from app.schemas.campaign import CampaignCreateRequest
from app.services.campaign_errors import (
    CampaignPublishFailedError,
    CampaignPublishOutcomeUnknownError,
)
from app.services.campaign_publishing_service import CampaignPublishingService
from app.services.campaign_service import CampaignService

logger = logging.getLogger(__name__)


class CampaignCreatorService:
    """Создавать локальный стартовый набор и при необходимости публиковать его."""

    def __init__(
        self,
        campaign_service: CampaignService,
        publishing_service: CampaignPublishingService | None,
        auto_publish: bool,
    ) -> None:
        self._campaigns = campaign_service
        self._publishing = publishing_service
        self._auto_publish = auto_publish

    async def create_campaign(self, payload: CampaignCreateRequest) -> Campaign:
        """Создать кампанию с двумя потоками и офером.

        При включённой автоматической публикации сразу выполняет полную
        публикацию стартового набора.
        """
        campaign = await self._campaigns.create_campaign(payload)
        if not self._auto_publish:
            return campaign
        if self._publishing is None:
            raise KeitaroConfigurationError(
                "Автоматическая публикация требует настроенного Keitaro API"
            )

        try:
            return await self._publishing.publish_campaign(campaign.id)
        except (CampaignPublishFailedError, CampaignPublishOutcomeUnknownError) as exc:
            logger.warning(
                "Автоматическая публикация кампании id=%s не удалась: %s",
                campaign.id,
                exc,
            )
            return await self._campaigns.get_campaign(campaign.id)
