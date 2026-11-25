"""Доменные перечисления кампаний Adrobot."""

from enum import StrEnum


class CampaignState(StrEnum):
    """Локальное состояние кампании."""

    ACTIVE = "active"
    ARCHIVED = "archived"


class PublishStatus(StrEnum):
    """Состояние первоначальной публикации кампании в Keitaro."""

    DRAFT = "draft"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    PUBLICATION_FAILED = "publication_failed"
    PUBLICATION_UNKNOWN = "publication_unknown"


class StreamKind(StrEnum):
    """Логический тип потока Adrobot."""

    GEO = "geo"
    OFFER = "offer"


class SyncStatus(StrEnum):
    """Состояние синхронизации потока или оффера с Keitaro."""

    PENDING_CREATE = "pending_create"
    SYNCED = "synced"
    PENDING_UPDATE = "pending_update"
    PENDING_DELETE = "pending_delete"
    REMOVED = "removed"
    FAILED = "failed"
    UNKNOWN = "unknown"
