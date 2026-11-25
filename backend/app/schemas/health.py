"""Схемы проверки работоспособности."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Ответ эндпоинта проверки работоспособности."""

    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable"]
