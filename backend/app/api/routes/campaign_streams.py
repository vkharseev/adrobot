"""Маршруты Campaign Editor."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_offer_service,
    get_stream_editor_service,
    get_stream_push_service,
    get_stream_sync_service,
)
from app.schemas.campaign import (
    CampaignEditorResponse,
    EditorActionError,
    EditorPushResponse,
)
from app.schemas.offer import OfferResponse
from app.schemas.stream import StreamOfferAddRequest, StreamResponse
from app.services.offer_service import OfferService
from app.services.stream_editor_service import StreamEditorService
from app.services.stream_push_service import PushIssue, PushReport, StreamPushService
from app.services.stream_sync_service import StreamSyncService

router = APIRouter(prefix="/campaigns", tags=["campaign-streams"])


@router.get(
    "/{campaign_id}/streams",
    response_model=CampaignEditorResponse,
    summary="Получить потоки и Offers кампании",
)
async def get_streams(
    campaign_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> CampaignEditorResponse:
    """Вернуть кампанию с потоками, Offers и флагами редактора."""
    campaign = await service.get_campaign(campaign_id)
    return CampaignEditorResponse.model_validate(campaign)


@router.get(
    "/{campaign_id}/streams/{stream_id}",
    response_model=StreamResponse,
    summary="Получить поток кампании",
)
async def get_stream(
    campaign_id: UUID,
    stream_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> StreamResponse:
    """Вернуть поток с Offers."""
    stream = await service.get_stream(campaign_id, stream_id)
    return StreamResponse.model_validate(stream)


@router.get(
    "/{campaign_id}/streams/{stream_id}/offers",
    response_model=StreamResponse,
    summary="Получить Offers потока",
)
async def get_stream_offers(
    campaign_id: UUID,
    stream_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> StreamResponse:
    """Вернуть поток с Offers."""
    stream = await service.list_offers(campaign_id, stream_id)
    return StreamResponse.model_validate(stream)


@router.get(
    "/{campaign_id}/streams/{stream_id}/offers/available",
    response_model=list[OfferResponse],
    summary="Найти Offers Keitaro для добавления",
)
async def list_available_offers(
    campaign_id: UUID,
    stream_id: UUID,
    editor: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
    offers: Annotated[OfferService, Depends(get_offer_service)],
    search: Annotated[str | None, Query(max_length=255)] = None,
) -> list[OfferResponse]:
    """Вернуть глобальные Offers, ещё не привязанные к потоку."""
    stream = await editor.list_offers(campaign_id, stream_id)
    attached = {offer.keitaro_offer_id for offer in stream.offers}
    available = await offers.list_available_offers(attached, search)
    return [OfferResponse.model_validate(offer) for offer in available]


@router.post(
    "/{campaign_id}/streams/{stream_id}/offers",
    response_model=CampaignEditorResponse,
    summary="Локально добавить Offer в поток",
)
async def add_offer(
    campaign_id: UUID,
    stream_id: UUID,
    payload: StreamOfferAddRequest,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> CampaignEditorResponse:
    """Добавить Offer локально без запроса в Keitaro."""
    campaign = await service.add_offer(
        campaign_id,
        stream_id,
        payload.keitaro_offer_id,
        payload.name,
    )
    return CampaignEditorResponse.model_validate(campaign)


@router.delete(
    "/{campaign_id}/streams/{stream_id}/offers/{offer_link_id}",
    response_model=CampaignEditorResponse,
    summary="Локально удалить Offer из потока",
)
async def remove_offer(
    campaign_id: UUID,
    stream_id: UUID,
    offer_link_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> CampaignEditorResponse:
    """Пометить Offer удалённым локально без запроса в Keitaro."""
    campaign = await service.remove_offer(campaign_id, stream_id, offer_link_id)
    return CampaignEditorResponse.model_validate(campaign)


@router.post(
    "/{campaign_id}/streams/{stream_id}/offers/{offer_link_id}/restore",
    response_model=CampaignEditorResponse,
    summary="Вернуть удалённый Offer",
)
async def restore_offer(
    campaign_id: UUID,
    stream_id: UUID,
    offer_link_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> CampaignEditorResponse:
    """Вернуть Offer в активный список локально."""
    campaign = await service.restore_offer(campaign_id, stream_id, offer_link_id)
    return CampaignEditorResponse.model_validate(campaign)


@router.post(
    "/{campaign_id}/streams/{stream_id}/offers/{offer_link_id}/pin",
    response_model=CampaignEditorResponse,
    summary="Зафиксировать вес Offer",
)
async def pin_offer(
    campaign_id: UUID,
    stream_id: UUID,
    offer_link_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> CampaignEditorResponse:
    """Зафиксировать текущий вес Offer."""
    campaign = await service.set_pin(
        campaign_id,
        stream_id,
        offer_link_id,
        locked=True,
    )
    return CampaignEditorResponse.model_validate(campaign)


@router.delete(
    "/{campaign_id}/streams/{stream_id}/offers/{offer_link_id}/pin",
    response_model=CampaignEditorResponse,
    summary="Снять фиксацию веса Offer",
)
async def unpin_offer(
    campaign_id: UUID,
    stream_id: UUID,
    offer_link_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> CampaignEditorResponse:
    """Снять фиксацию веса Offer."""
    campaign = await service.set_pin(
        campaign_id,
        stream_id,
        offer_link_id,
        locked=False,
    )
    return CampaignEditorResponse.model_validate(campaign)


@router.post(
    "/{campaign_id}/streams/fetch",
    response_model=CampaignEditorResponse,
    summary="Получить потоки и Offers из Keitaro",
)
async def fetch_streams(
    campaign_id: UUID,
    service: Annotated[StreamSyncService, Depends(get_stream_sync_service)],
) -> CampaignEditorResponse:
    """Выполнить Fetch Streams from KT."""
    campaign, warnings = await service.fetch_streams(campaign_id)
    response = CampaignEditorResponse.model_validate(campaign)
    return response.model_copy(update={"warnings": warnings})


@router.post(
    "/{campaign_id}/streams/push",
    response_model=EditorPushResponse,
    summary="Отправить изменения потоков в Keitaro",
)
async def push_streams(
    campaign_id: UUID,
    service: Annotated[StreamPushService, Depends(get_stream_push_service)],
) -> EditorPushResponse:
    """Выполнить Push to KT."""
    campaign, report = await service.push_streams(campaign_id)
    base = CampaignEditorResponse.model_validate(campaign)
    return EditorPushResponse(
        **base.model_dump(),
        result=_push_result(report),
        errors=[_push_error(issue) for issue in report.issues],
    )


@router.post(
    "/{campaign_id}/streams/cancel",
    response_model=CampaignEditorResponse,
    summary="Отменить неопубликованные изменения",
)
async def cancel_changes(
    campaign_id: UUID,
    service: Annotated[StreamEditorService, Depends(get_stream_editor_service)],
) -> CampaignEditorResponse:
    """Отменить локальные изменения Offers без запроса в Keitaro."""
    campaign = await service.cancel(campaign_id)
    return CampaignEditorResponse.model_validate(campaign)


def _push_result(report: PushReport) -> str:
    """Определить итог Push."""
    if report.attempted == 0:
        return "no_changes"
    if not report.issues:
        return "success"
    if report.succeeded > 0:
        return "partial"
    return "failed"


def _push_error(issue: PushIssue) -> EditorActionError:
    """Преобразовать доменную ошибку Push в API-схему."""
    return EditorActionError(
        stream_id=issue.stream_id,
        stream_name=issue.stream_name,
        offer_link_id=issue.offer_link_id,
        keitaro_offer_id=issue.keitaro_offer_id,
        message=issue.message,
        code=issue.code,
    )
