"""Сохранение Pin при удалении Offer.

Revision ID: 0006_offer_previous_pin
Revises: 0005_stream_editor_state
Create Date: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_offer_previous_pin"
down_revision: str | None = "0005_stream_editor_state"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Сохранять состояние Pin при удалении Offer."""
    op.add_column(
        "streams_offers",
        sa.Column("previous_is_weight_locked", sa.Boolean(), nullable=True),
    )


def downgrade() -> None:
    """Удалить сохранённое состояние Pin."""
    op.drop_column("streams_offers", "previous_is_weight_locked")
