"""Pydantic-схемы Offers для выбора в Campaign Creator."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class OfferResponse(BaseModel):
    """Краткое представление глобального Offer Keitaro."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    state: str | None = None
    action_type: str | None = None
    action_payload: str | dict[str, Any] | None = None
    country: list[str] = Field(default_factory=list)
