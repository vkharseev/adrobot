"""Маршруты выбора глобальных Offers Keitaro."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import get_offer_service
from app.schemas.offer import OfferResponse
from app.services.offer_service import OfferService

router = APIRouter(prefix="/offers", tags=["offers"])


@router.get(
    "",
    response_model=list[OfferResponse],
    summary="Получить или найти Offers Keitaro",
)
async def list_offers(
    service: Annotated[OfferService, Depends(get_offer_service)],
    search: Annotated[str | None, Query(max_length=255)] = None,
) -> list[OfferResponse]:
    """Вернуть Offers Keitaro с необязательной фильтрацией."""
    offers = await service.list_offers(search)
    return [OfferResponse.model_validate(offer) for offer in offers]


@router.get(
    "/{offer_id}",
    response_model=OfferResponse,
    summary="Получить Offer Keitaro по ID",
)
async def get_offer(
    offer_id: Annotated[int, Path(gt=0)],
    service: Annotated[OfferService, Depends(get_offer_service)],
) -> OfferResponse:
    """Вернуть глобальный Offer Keitaro по ID."""
    offer = await service.get_offer(offer_id)
    return OfferResponse.model_validate(offer)
