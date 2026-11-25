"""Точка входа FastAPI-приложения Adrobot."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api.exception_handlers import register_exception_handlers
from app.api.routes import campaign_streams, campaigns, health, offers
from app.clients.keitaro_client import create_keitaro_client
from app.clients.keitaro_errors import KeitaroConfigurationError
from app.clients.keitaro_protocol import KeitaroClientProtocol
from app.core.config import get_settings
from app.core.database import get_engine
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Управлять жизненным циклом приложения."""
    configure_logging()
    settings = get_settings()
    logger.info("Запуск Adrobot Backend (env=%s)", settings.app_env)

    keitaro_client: KeitaroClientProtocol | None = None
    try:
        keitaro_client = create_keitaro_client(settings)
    except KeitaroConfigurationError:
        logger.exception("Не удалось создать KeitaroClient: проверьте конфигурацию Keitaro")

    if settings.campaign_auto_publish and keitaro_client is None:
        raise KeitaroConfigurationError(
            "CAMPAIGN_AUTO_PUBLISH=true требует настроенного Keitaro API"
        )

    app.state.keitaro_client = keitaro_client
    if keitaro_client is None:
        logger.info("KeitaroClient не создан: Keitaro API не настроен или конфигурация некорректна")

    try:
        yield
    finally:
        if keitaro_client is not None:
            await keitaro_client.aclose()
        await get_engine().dispose()
        logger.info("Остановка Adrobot Backend")


def create_app() -> FastAPI:
    """Создать FastAPI-приложение."""
    app = FastAPI(
        title="Adrobot API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(health.router)
    app.include_router(campaigns.router)
    app.include_router(campaign_streams.router)
    app.include_router(offers.router)
    register_exception_handlers(app)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        """Вернуть безопасный ответ при необработанной ошибке."""
        logger.error(
            "Необработанная ошибка %s при обработке %s",
            type(exc).__name__,
            request.url.path,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )

    return app


app = create_app()
