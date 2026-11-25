"""Обработчики доменных и внешних исключений API."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.clients.keitaro_errors import (
    KeitaroConfigurationError,
    KeitaroHTTPError,
    KeitaroResponseError,
    KeitaroTimeoutError,
    KeitaroTransportError,
)
from app.models.enums import PublishStatus
from app.services.campaign_errors import (
    CampaignNotFoundError,
    CampaignPublishFailedError,
    CampaignPublishOutcomeUnknownError,
    CampaignPublishSaveError,
    CampaignReconcileAmbiguousError,
    CampaignReconcileIncompleteError,
    CampaignStateConflictError,
    CampaignStorageError,
)
from app.services.stream_errors import (
    DuplicateStreamOfferError,
    EditorStateConflictError,
    StreamNotFoundError,
    StreamOfferNotFoundError,
    StreamRemoteConflictError,
    StreamStorageError,
    StreamSyncAmbiguousError,
    WeightDistributionError,
)


def register_exception_handlers(app: FastAPI) -> None:
    """Зарегистрировать преобразование исключений в HTTP-ответы."""

    @app.exception_handler(CampaignNotFoundError)
    async def _campaign_not_found_handler(
        request: Request,
        exc: CampaignNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(CampaignStateConflictError)
    async def _campaign_state_conflict_handler(
        request: Request,
        exc: CampaignStateConflictError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": str(exc),
                "publish_status": exc.publish_status,
            },
        )

    @app.exception_handler(CampaignPublishFailedError)
    async def _campaign_publish_failed_handler(
        request: Request,
        exc: CampaignPublishFailedError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "detail": str(exc),
                "publish_status": PublishStatus.PUBLICATION_FAILED.value,
            },
        )

    @app.exception_handler(CampaignPublishOutcomeUnknownError)
    async def _campaign_publish_unknown_handler(
        request: Request,
        exc: CampaignPublishOutcomeUnknownError,
    ) -> JSONResponse:
        status_code = (
            status.HTTP_504_GATEWAY_TIMEOUT if exc.timed_out else status.HTTP_502_BAD_GATEWAY
        )
        return JSONResponse(
            status_code=status_code,
            content={
                "detail": str(exc),
                "publish_status": PublishStatus.PUBLICATION_UNKNOWN.value,
            },
        )

    @app.exception_handler(CampaignPublishSaveError)
    async def _campaign_publish_save_handler(
        request: Request,
        exc: CampaignPublishSaveError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": str(exc),
                "publish_status": PublishStatus.PUBLISHING.value,
            },
        )

    @app.exception_handler(CampaignReconcileAmbiguousError)
    async def _campaign_reconcile_ambiguous_handler(
        request: Request,
        exc: CampaignReconcileAmbiguousError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(CampaignReconcileIncompleteError)
    async def _campaign_reconcile_incomplete_handler(
        request: Request,
        exc: CampaignReconcileIncompleteError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"detail": str(exc)},
        )

    @app.exception_handler(CampaignStorageError)
    async def _campaign_storage_handler(
        request: Request,
        exc: CampaignStorageError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": str(exc)},
        )

    @app.exception_handler(StreamNotFoundError)
    async def _stream_not_found_handler(
        request: Request,
        exc: StreamNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(StreamOfferNotFoundError)
    async def _stream_offer_not_found_handler(
        request: Request,
        exc: StreamOfferNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(DuplicateStreamOfferError)
    async def _duplicate_stream_offer_handler(
        request: Request,
        exc: DuplicateStreamOfferError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(EditorStateConflictError)
    async def _editor_state_conflict_handler(
        request: Request,
        exc: EditorStateConflictError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(WeightDistributionError)
    async def _weight_distribution_handler(
        request: Request,
        exc: WeightDistributionError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(StreamSyncAmbiguousError)
    async def _stream_sync_ambiguous_handler(
        request: Request,
        exc: StreamSyncAmbiguousError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(StreamRemoteConflictError)
    async def _stream_remote_conflict_handler(
        request: Request,
        exc: StreamRemoteConflictError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(StreamStorageError)
    async def _stream_storage_handler(
        request: Request,
        exc: StreamStorageError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": str(exc)},
        )

    @app.exception_handler(KeitaroConfigurationError)
    async def _keitaro_configuration_handler(
        request: Request,
        exc: KeitaroConfigurationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc)},
        )

    @app.exception_handler(KeitaroHTTPError)
    async def _keitaro_http_handler(
        request: Request,
        exc: KeitaroHTTPError,
    ) -> JSONResponse:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"detail": "Объект не найден в Keitaro"},
            )
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"detail": "Keitaro вернул ошибку"},
        )

    @app.exception_handler(KeitaroTimeoutError)
    async def _keitaro_timeout_handler(
        request: Request,
        exc: KeitaroTimeoutError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={"detail": "Keitaro не ответил вовремя"},
        )

    @app.exception_handler(KeitaroTransportError)
    async def _keitaro_transport_handler(
        request: Request,
        exc: KeitaroTransportError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"detail": "Не удалось соединиться с Keitaro"},
        )

    @app.exception_handler(KeitaroResponseError)
    async def _keitaro_response_handler(
        request: Request,
        exc: KeitaroResponseError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"detail": "Keitaro вернул некорректный ответ"},
        )
