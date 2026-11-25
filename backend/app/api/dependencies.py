"""Общие зависимости FastAPI."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.keitaro_errors import KeitaroConfigurationError
from app.clients.keitaro_protocol import KeitaroClientProtocol
from app.core.config import get_settings
from app.core.database import get_db_session
from app.services.campaign_creator_service import CampaignCreatorService
from app.services.campaign_publishing_service import CampaignPublishingService
from app.services.campaign_service import CampaignService
from app.services.offer_service import OfferService
from app.services.stream_editor_service import StreamEditorService
from app.services.stream_push_service import StreamPushService
from app.services.stream_sync_service import StreamSyncService

__all__ = [
    "get_campaign_creator_service",
    "get_campaign_publishing_service",
    "get_campaign_service",
    "get_db_session",
    "get_keitaro_client",
    "get_offer_service",
    "get_optional_keitaro_client",
    "get_stream_editor_service",
    "get_stream_push_service",
    "get_stream_sync_service",
]


def get_optional_keitaro_client(request: Request) -> KeitaroClientProtocol | None:
    """Вернуть Keitaro-клиент или None, если он не настроен."""
    return getattr(request.app.state, "keitaro_client", None)


def get_keitaro_client(request: Request) -> KeitaroClientProtocol:
    """Вернуть KeitaroClient, созданный в lifespan приложения."""
    client = get_optional_keitaro_client(request)
    if client is None:
        raise KeitaroConfigurationError(
            "Keitaro API не настроен: задайте KEITARO_BASE_URL и KEITARO_API_KEY"
        )
    return client


def get_campaign_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CampaignService:
    """Создать сервис локальных кампаний."""
    return CampaignService(session)


def get_campaign_creator_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    keitaro_client: Annotated[
        KeitaroClientProtocol | None,
        Depends(get_optional_keitaro_client),
    ],
) -> CampaignCreatorService:
    """Создать сервис создания кампании с опциональной автопубликацией."""
    settings = get_settings()
    campaign_service = CampaignService(session)
    publishing_service: CampaignPublishingService | None = None
    if settings.campaign_auto_publish:
        if keitaro_client is None:
            raise KeitaroConfigurationError(
                "Автоматическая публикация требует настроенного Keitaro API"
            )
        publishing_service = CampaignPublishingService(
            session,
            keitaro_client,
        )
    return CampaignCreatorService(
        campaign_service,
        publishing_service,
        settings.campaign_auto_publish,
    )


def get_campaign_publishing_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    keitaro_client: Annotated[KeitaroClientProtocol, Depends(get_keitaro_client)],
) -> CampaignPublishingService:
    """Создать сервис публикации кампаний."""
    return CampaignPublishingService(session, keitaro_client)


def get_offer_service(
    keitaro_client: Annotated[KeitaroClientProtocol, Depends(get_keitaro_client)],
) -> OfferService:
    """Создать сервис чтения Offers Keitaro."""
    return OfferService(keitaro_client)


def get_stream_editor_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> StreamEditorService:
    """Создать сервис локальных операций Campaign Editor."""
    return StreamEditorService(session)


def get_stream_sync_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    keitaro_client: Annotated[KeitaroClientProtocol, Depends(get_keitaro_client)],
) -> StreamSyncService:
    """Создать сервис Fetch потоков из Keitaro."""
    return StreamSyncService(session, keitaro_client)


def get_stream_push_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    keitaro_client: Annotated[KeitaroClientProtocol, Depends(get_keitaro_client)],
) -> StreamPushService:
    """Создать сервис Push изменений потоков в Keitaro."""
    return StreamPushService(session, keitaro_client)
