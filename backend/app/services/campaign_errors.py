"""Доменные ошибки Campaign Creator."""

from __future__ import annotations

from uuid import UUID


class CampaignError(Exception):
    """Базовая ошибка работы с кампанией."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class CampaignNotFoundError(CampaignError):
    """Кампания не найдена."""

    def __init__(self, campaign_id: UUID) -> None:
        super().__init__(f"Кампания {campaign_id} не найдена")
        self.campaign_id = campaign_id


class CampaignStateConflictError(CampaignError):
    """Операция недопустима в текущем состоянии кампании."""

    def __init__(self, message: str, *, publish_status: str) -> None:
        super().__init__(message)
        self.publish_status = publish_status


class CampaignStorageError(CampaignError):
    """Не удалось сохранить локальные данные кампании."""


class CampaignPublishFailedError(CampaignError):
    """Keitaro подтвердил отказ при публикации кампании."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class CampaignPublishOutcomeUnknownError(CampaignError):
    """Результат публикации кампании в Keitaro неизвестен."""

    def __init__(self, message: str, *, timed_out: bool = False) -> None:
        super().__init__(message)
        self.timed_out = timed_out


class CampaignPublishSaveError(CampaignError):
    """Keitaro создал кампанию, но локальное сохранение результата не удалось."""


class CampaignReconcileAmbiguousError(CampaignError):
    """Найдено несколько кампаний Keitaro с одинаковым alias."""


class CampaignReconcileIncompleteError(CampaignError):
    """Не удалось получить полный список кампаний Keitaro."""
