"""Создание таблиц streams и streams_offers.

Revision ID: 0004_streams_offers
Revises: 0003_remove_campaign_geo_offer
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_streams_offers"
down_revision: str | None = "0003_remove_campaign_geo_offer"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYNC_STATUS_CHECK = (
    "sync_status IN ('pending_create', 'synced', 'pending_update', "
    "'pending_delete', 'removed', 'failed', 'unknown')"
)
SCHEMA_CHECK = "\"schema\" IN ('landings', 'redirect', 'action')"


def upgrade() -> None:
    """Создать таблицы потоков и связей с офферами."""
    op.create_table(
        "streams",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("keitaro_stream_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column(
            "keitaro_type",
            sa.String(length=16),
            server_default=sa.text("'regular'"),
            nullable=False,
        ),
        sa.Column("schema", sa.String(length=16), nullable=False),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column(
            "action_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("geo_code", sa.String(length=2), nullable=True),
        sa.Column(
            "filters",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "sync_status",
            sa.String(length=32),
            server_default=sa.text("'pending_create'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('geo', 'offer')",
            name="ck_streams_kind",
        ),
        sa.CheckConstraint(
            "keitaro_type IN ('regular', 'forced', 'default')",
            name="ck_streams_keitaro_type",
        ),
        sa.CheckConstraint(SCHEMA_CHECK, name="ck_streams_schema"),
        sa.CheckConstraint(
            SYNC_STATUS_CHECK,
            name="ck_streams_sync_status",
        ),
        sa.CheckConstraint(
            "(kind = 'geo' AND geo_code IS NOT NULL) OR (kind = 'offer' AND geo_code IS NULL)",
            name="ck_streams_geo_code_by_kind",
        ),
        sa.CheckConstraint(
            "geo_code IS NULL OR geo_code ~ '^[A-Z]{2}$'",
            name="ck_streams_geo_code_format",
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["campaigns.id"],
            name="fk_streams_campaign_id_campaigns",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_streams"),
        sa.UniqueConstraint(
            "campaign_id",
            "keitaro_stream_id",
            name="uq_streams_campaign_keitaro",
        ),
        sa.UniqueConstraint(
            "campaign_id",
            "geo_code",
            name="uq_streams_campaign_geo",
        ),
    )
    op.create_table(
        "streams_offers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("stream_id", sa.Uuid(), nullable=False),
        sa.Column("keitaro_offer_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "keitaro_offer_stream_id",
            sa.BigInteger(),
            nullable=True,
        ),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column(
            "weight",
            sa.Numeric(precision=10, scale=4),
            server_default=sa.text("100"),
            nullable=False,
        ),
        sa.Column(
            "is_weight_locked",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "is_archived",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "sync_status",
            sa.String(length=32),
            server_default=sa.text("'pending_create'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "keitaro_offer_id > 0",
            name="ck_streams_offers_offer_id_positive",
        ),
        sa.CheckConstraint(
            "weight >= 0 AND weight <= 100",
            name="ck_streams_offers_weight_range",
        ),
        sa.CheckConstraint(
            SYNC_STATUS_CHECK,
            name="ck_streams_offers_sync_status",
        ),
        sa.ForeignKeyConstraint(
            ["stream_id"],
            ["streams.id"],
            name="fk_streams_offers_stream_id_streams",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_streams_offers"),
        sa.UniqueConstraint(
            "stream_id",
            "keitaro_offer_id",
            name="uq_streams_offers_stream_offer",
        ),
        sa.UniqueConstraint(
            "keitaro_offer_stream_id",
            name="uq_streams_offers_keitaro_id",
        ),
    )


def downgrade() -> None:
    """Удалить таблицы потоков и офферов."""
    op.drop_table("streams_offers")
    op.drop_table("streams")
