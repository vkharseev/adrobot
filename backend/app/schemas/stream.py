"""Pydantic-схемы потоков и Offers кампании."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.models.enums import StreamKind, SyncStatus

EditorStatus = Literal["synced", "pending", "failed", "unknown"]
PENDING_SYNC_STATUSES = frozenset(
    {
        SyncStatus.PENDING_CREATE,
        SyncStatus.PENDING_UPDATE,
        SyncStatus.PENDING_DELETE,
        SyncStatus.FAILED,
        SyncStatus.UNKNOWN,
    }
)
OfferId = Annotated[int, Field(gt=0)]


class StreamOfferAddRequest(BaseModel):
    """Запрос локального добавления Offer в поток."""

    model_config = ConfigDict(extra="forbid")

    keitaro_offer_id: OfferId
    name: str | None = Field(default=None, max_length=255)


class StreamOfferResponse(BaseModel):
    """Представление Offer в потоке."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    keitaro_offer_id: int
    keitaro_offer_stream_id: int | None
    name: str | None
    weight: float
    is_weight_locked: bool
    is_archived: bool
    sync_status: SyncStatus


class StreamResponse(BaseModel):
    """Представление потока кампании."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    campaign_id: UUID
    keitaro_stream_id: int | None
    name: str
    kind: StreamKind
    keitaro_type: str
    stream_schema: str = Field(alias="schema")
    action_type: str
    action_payload: str | dict[str, Any] | None
    geo_code: str | None
    filters: list[dict[str, Any]] | None
    sync_status: SyncStatus
    offers: list[StreamOfferResponse] = Field(default_factory=list)

    @computed_field
    @property
    def has_pending_changes(self) -> bool:
        """Проверить наличие несинхронизированных изменений потока."""
        statuses = [self.sync_status, *(offer.sync_status for offer in self.offers)]
        return any(status in PENDING_SYNC_STATUSES for status in statuses)

    @computed_field
    @property
    def editor_status(self) -> EditorStatus:
        """Вернуть агрегированное состояние редактора для потока."""
        statuses = [self.sync_status, *(offer.sync_status for offer in self.offers)]
        if SyncStatus.UNKNOWN in statuses:
            return "unknown"
        if SyncStatus.FAILED in statuses:
            return "failed"
        if any(status in PENDING_SYNC_STATUSES for status in statuses):
            return "pending"
        return "synced"
