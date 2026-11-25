"""SQLAlchemy-модель кампании Adrobot."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import CampaignState, PublishStatus

if TYPE_CHECKING:
    from app.models.stream import Stream


class Campaign(Base):
    """Локальная кампания Adrobot."""

    __tablename__ = "campaigns"
    __table_args__ = (
        UniqueConstraint("alias", name="uq_campaigns_alias"),
        UniqueConstraint(
            "keitaro_campaign_id",
            name="uq_campaigns_keitaro_campaign_id",
        ),
        CheckConstraint(
            "length(btrim(name)) > 0",
            name="ck_campaigns_name_not_blank",
        ),
        CheckConstraint("domain_id > 0", name="ck_campaigns_domain_id_positive"),
        CheckConstraint("group_id > 0", name="ck_campaigns_group_id_positive"),
        CheckConstraint(
            "traffic_source_id > 0",
            name="ck_campaigns_traffic_source_id_positive",
        ),
        CheckConstraint(
            "state IN ('active', 'archived')",
            name="ck_campaigns_state",
        ),
        CheckConstraint(
            "publish_status IN ('draft', 'publishing', 'published', "
            "'publication_failed', 'publication_unknown')",
            name="ck_campaigns_publish_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    keitaro_campaign_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    alias: Mapped[str] = mapped_column(String(255), nullable=False)
    domain_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    group_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    traffic_source_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CampaignState.ACTIVE.value,
        server_default=text("'active'"),
    )
    publish_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=PublishStatus.DRAFT.value,
        server_default=text("'draft'"),
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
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
    streams: Mapped[list["Stream"]] = relationship(  # noqa: UP037
        back_populates="campaign",
        cascade="all, delete-orphan",
        order_by="Stream.kind",
    )
