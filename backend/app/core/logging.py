"""Настройка логирования приложения."""

import logging

from app.core.config import get_settings


def configure_logging() -> None:
    """Настроить базовое логирование Backend."""
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )
