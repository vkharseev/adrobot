"""SQLAlchemy-модели потоков и офферов кампании."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import SyncStatus

if TYPE_CHECKING:
    from app.models.campaign import Campaign

SYNC_STATUS_VALUES = (
    "sync_status IN ('pending_create', 'synced', 'pending_update', "
    "'pending_delete', 'removed', 'failed', 'unknown')"
)


class Stream(Base):
    """Поток кампании Adrobot."""

    __tablename__ = "streams"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id",
            "keitaro_stream_id",
            name="uq_streams_campaign_keitaro",
        ),
        UniqueConstraint(
            "campaign_id",
            "geo_code",
            name="uq_streams_campaign_geo",
        ),
        CheckConstraint(
            "kind IN ('geo', 'offer')",
            name="ck_streams_kind",
        ),
        CheckConstraint(
            "keitaro_type IN ('regular', 'forced', 'default')",
            name="ck_streams_keitaro_type",
        ),
        CheckConstraint(
            "\"schema\" IN ('landings', 'redirect', 'action')",
            name="ck_streams_schema",
        ),
        CheckConstraint(SYNC_STATUS_VALUES, name="ck_streams_sync_status"),
        CheckConstraint(
            "(kind = 'geo' AND geo_code IS NOT NULL) OR (kind = 'offer' AND geo_code IS NULL)",
            name="ck_streams_geo_code_by_kind",
        ),
        CheckConstraint(
            "geo_code IS NULL OR geo_code ~ '^[A-Z]{2}$'",
            name="ck_streams_geo_code_format",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "campaigns.id",
            ondelete="CASCADE",
            name="fk_streams_campaign_id_campaigns",
        ),
        nullable=False,
    )
    keitaro_stream_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    keitaro_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="regular",
        server_default=text("'regular'"),
    )
    stream_schema: Mapped[str] = mapped_column("schema", String(16), nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    action_payload: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    geo_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    filters: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    sync_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SyncStatus.PENDING_CREATE.value,
        server_default=text("'pending_create'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    campaign: Mapped["Campaign"] = relationship(  # noqa: UP037
        back_populates="streams"
    )
    offers: Mapped[list["StreamOffer"]] = relationship(  # noqa: UP037
        back_populates="stream",
        cascade="all, delete-orphan",
        order_by="StreamOffer.created_at",
    )


class StreamOffer(Base):
    """Связь Offer с потоком кампании."""

    __tablename__ = "streams_offers"
    __table_args__ = (
        UniqueConstraint(
            "stream_id",
            "keitaro_offer_id",
            name="uq_streams_offers_stream_offer",
        ),
        UniqueConstraint(
            "keitaro_offer_stream_id",
            name="uq_streams_offers_keitaro_id",
        ),
        CheckConstraint(
            "keitaro_offer_id > 0",
            name="ck_streams_offers_offer_id_positive",
        ),
        CheckConstraint(
            "weight >= 0 AND weight <= 100",
            name="ck_streams_offers_weight_range",
        ),
        CheckConstraint(
            "synced_weight IS NULL OR (synced_weight >= 0 AND synced_weight <= 100)",
            name="ck_streams_offers_synced_weight_range",
        ),
        CheckConstraint(
            "previous_weight IS NULL OR (previous_weight >= 0 AND previous_weight <= 100)",
            name="ck_streams_offers_previous_weight_range",
        ),
        CheckConstraint(
            SYNC_STATUS_VALUES,
            name="ck_streams_offers_sync_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    stream_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "streams.id",
            ondelete="CASCADE",
            name="fk_streams_offers_stream_id_streams",
        ),
        nullable=False,
    )
    keitaro_offer_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    keitaro_offer_stream_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    weight: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        nullable=False,
        default=Decimal("100"),
        server_default=text("100"),
    )
    is_weight_locked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    synced_weight: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 4),
        nullable=True,
    )
    synced_is_archived: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )
    synced_is_weight_locked: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )
    previous_weight: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 4),
        nullable=True,
    )
    previous_is_weight_locked: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )
    sync_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SyncStatus.PENDING_CREATE.value,
        server_default=text("'pending_create'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    stream: Mapped["Stream"] = relationship(  # noqa: UP037
        back_populates="offers"
    )
