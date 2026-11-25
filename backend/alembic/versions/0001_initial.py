"""Начальная пустая миграция.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-20

"""

from collections.abc import Sequence

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Создать служебную запись версии миграций.

    Alembic создаёт таблицу alembic_version автоматически.
    Бизнес-таблицы в KTR-02 не создаются.
    """


def downgrade() -> None:
    """Откатить миграцию."""
