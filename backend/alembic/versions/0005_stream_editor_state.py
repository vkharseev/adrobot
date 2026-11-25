"""Снимки состояния Offers для Campaign Editor.

Revision ID: 0005_stream_editor_state
Revises: 0004_streams_offers
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_stream_editor_state"
down_revision: str | None = "0004_streams_offers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Добавить снимки последнего синхронизированного состояния Offers."""
    op.add_column(
        "streams_offers",
        sa.Column("synced_weight", sa.Numeric(precision=10, scale=4), nullable=True),
    )
    op.add_column(
        "streams_offers",
        sa.Column("synced_is_archived", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "streams_offers",
        sa.Column("synced_is_weight_locked", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "streams_offers",
        sa.Column("previous_weight", sa.Numeric(precision=10, scale=4), nullable=True),
    )
    op.create_check_constraint(
        "ck_streams_offers_synced_weight_range",
        "streams_offers",
        "synced_weight IS NULL OR (synced_weight >= 0 AND synced_weight <= 100)",
    )
    op.create_check_constraint(
        "ck_streams_offers_previous_weight_range",
        "streams_offers",
        "previous_weight IS NULL OR (previous_weight >= 0 AND previous_weight <= 100)",
    )

    op.execute(
        sa.text(
            """
            UPDATE streams_offers
            SET synced_weight = weight,
                synced_is_archived = is_archived,
                synced_is_weight_locked = is_weight_locked
            WHERE sync_status = 'synced'
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE streams_offers
            SET synced_weight = 0,
                synced_is_archived = true,
                synced_is_weight_locked = is_weight_locked
            WHERE sync_status = 'removed'
            """
        )
    )


def downgrade() -> None:
    """Удалить снимки состояния Offers."""
    op.drop_constraint(
        "ck_streams_offers_previous_weight_range",
        "streams_offers",
        type_="check",
    )
    op.drop_constraint(
        "ck_streams_offers_synced_weight_range",
        "streams_offers",
        type_="check",
    )
    op.drop_column("streams_offers", "previous_weight")
    op.drop_column("streams_offers", "synced_is_weight_locked")
    op.drop_column("streams_offers", "synced_is_archived")
    op.drop_column("streams_offers", "synced_weight")
