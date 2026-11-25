"""Pydantic-схемы API."""

from app.schemas.campaign import (
    CampaignCreateRequest,
    CampaignDetailsResponse,
    CampaignEditorResponse,
    CampaignResponse,
    EditorActionError,
    EditorPushResponse,
)
from app.schemas.offer import OfferResponse
from app.schemas.stream import (
    StreamOfferAddRequest,
    StreamOfferResponse,
    StreamResponse,
)

__all__ = [
    "CampaignCreateRequest",
    "CampaignDetailsResponse",
    "CampaignEditorResponse",
    "CampaignResponse",
    "EditorActionError",
    "EditorPushResponse",
    "OfferResponse",
    "StreamOfferAddRequest",
    "StreamOfferResponse",
    "StreamResponse",
]
