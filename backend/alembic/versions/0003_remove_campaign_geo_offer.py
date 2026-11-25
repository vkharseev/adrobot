"""Удаление geo_code и keitaro_offer_id из таблицы campaigns.

Revision ID: 0003_remove_campaign_geo_offer
Revises: 0002_campaigns
Create Date: 2026-11-21

Значения этих полей больше не хранятся в кампании: они принимаются и
валидируются API создания кампании, а используются в KTR-05 при создании
стартовых потоков.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_remove_campaign_geo_offer"
down_revision: str | None = "0002_campaigns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Удалить geo_code и keitaro_offer_id из campaigns."""
    op.drop_constraint(
        "ck_campaigns_geo_code_format",
        "campaigns",
        type_="check",
    )
    op.drop_constraint(
        "ck_campaigns_keitaro_offer_id_positive",
        "campaigns",
        type_="check",
    )
    op.drop_column("campaigns", "geo_code")
    op.drop_column("campaigns", "keitaro_offer_id")


def downgrade() -> None:
    """Вернуть поля в схему.

    Исходные значения полей не сохранялись и не могут быть восстановлены.
    Существующие строки получат значения по умолчанию.
    """
    op.add_column(
        "campaigns",
        sa.Column(
            "geo_code",
            sa.String(length=2),
            nullable=False,
            server_default=sa.text("'AU'"),
        ),
    )
    op.add_column(
        "campaigns",
        sa.Column(
            "keitaro_offer_id",
            sa.BigInteger(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.alter_column("campaigns", "geo_code", server_default=None)
    op.alter_column("campaigns", "keitaro_offer_id", server_default=None)
    op.create_check_constraint(
        "ck_campaigns_geo_code_format",
        "campaigns",
        "geo_code ~ '^[A-Z]{2}$'",
    )
    op.create_check_constraint(
        "ck_campaigns_keitaro_offer_id_positive",
        "campaigns",
        "keitaro_offer_id > 0",
    )
