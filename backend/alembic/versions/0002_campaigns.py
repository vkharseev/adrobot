"""Создание таблицы кампаний.

Revision ID: 0002_campaigns
Revises: 0001_initial
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_campaigns"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Создать таблицу campaigns."""
    op.create_table(
        "campaigns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("keitaro_campaign_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("alias", sa.String(length=255), nullable=False),
        sa.Column("geo_code", sa.String(length=2), nullable=False),
        sa.Column("keitaro_offer_id", sa.BigInteger(), nullable=False),
        sa.Column("domain_id", sa.BigInteger(), nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("traffic_source_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "state",
            sa.String(length=32),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "publish_status",
            sa.String(length=32),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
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
            "length(btrim(name)) > 0",
            name="ck_campaigns_name_not_blank",
        ),
        sa.CheckConstraint(
            "geo_code ~ '^[A-Z]{2}$'",
            name="ck_campaigns_geo_code_format",
        ),
        sa.CheckConstraint(
            "keitaro_offer_id > 0",
            name="ck_campaigns_keitaro_offer_id_positive",
        ),
        sa.CheckConstraint(
            "domain_id > 0",
            name="ck_campaigns_domain_id_positive",
        ),
        sa.CheckConstraint(
            "group_id > 0",
            name="ck_campaigns_group_id_positive",
        ),
        sa.CheckConstraint(
            "traffic_source_id > 0",
            name="ck_campaigns_traffic_source_id_positive",
        ),
        sa.CheckConstraint(
            "state IN ('active', 'archived')",
            name="ck_campaigns_state",
        ),
        sa.CheckConstraint(
            "publish_status IN ('draft', 'publishing', 'published', "
            "'publication_failed', 'publication_unknown')",
            name="ck_campaigns_publish_status",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_campaigns"),
        sa.UniqueConstraint("alias", name="uq_campaigns_alias"),
        sa.UniqueConstraint(
            "keitaro_campaign_id",
            name="uq_campaigns_keitaro_campaign_id",
        ),
    )


def downgrade() -> None:
    """Удалить таблицу campaigns."""
    op.drop_table("campaigns")
