"""Доменные ошибки Campaign Editor."""

from __future__ import annotations

import uuid


class StreamError(Exception):
    """Базовая ошибка работы с потоками и Offers."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class StreamNotFoundError(StreamError):
    """Поток не найден."""

    def __init__(self, campaign_id: uuid.UUID, stream_id: uuid.UUID) -> None:
        super().__init__(f"Поток {stream_id} кампании {campaign_id} не найден")
        self.campaign_id = campaign_id
        self.stream_id = stream_id


class StreamOfferNotFoundError(StreamError):
    """Связь Offer с потоком не найдена."""

    def __init__(self, stream_id: uuid.UUID, offer_link_id: uuid.UUID) -> None:
        super().__init__(f"Offer {offer_link_id} потока {stream_id} не найден")
        self.stream_id = stream_id
        self.offer_link_id = offer_link_id


class DuplicateStreamOfferError(StreamError):
    """Offer уже привязан к потоку."""

    def __init__(self, keitaro_offer_id: int) -> None:
        super().__init__(f"Offer {keitaro_offer_id} уже добавлен в поток")
        self.keitaro_offer_id = keitaro_offer_id


class WeightDistributionError(StreamError):
    """Не удалось корректно распределить веса Offers."""


class EditorStateConflictError(StreamError):
    """Операция недопустима в текущем состоянии редактора."""


class StreamRemoteConflictError(StreamError):
    """Локальные данные расходятся с актуальным состоянием Keitaro."""


class StreamSyncAmbiguousError(StreamError):
    """Удалённый поток нельзя однозначно сопоставить локальному."""


class StreamStorageError(StreamError):
    """Не удалось сохранить локальные данные потоков."""
