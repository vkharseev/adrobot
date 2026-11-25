"""Тест применения Alembic-миграций на чистой базе данных."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url


@pytest.mark.integration
def test_alembic_migration_creates_campaign_schema(
    temp_database: str,
) -> None:
    """Применить миграции на чистой БД и проверить структуру кампании."""
    backend_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = temp_database

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_root,
        env=environment,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, "alembic upgrade head завершился ошибкой"

    sync_url = make_url(temp_database)
    engine = create_engine(sync_url)
    try:
        with engine.connect() as connection:
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            assert {
                "campaigns",
                "streams",
                "streams_offers",
                "alembic_version",
            } <= tables

            campaign_columns = {column["name"] for column in inspector.get_columns("campaigns")}
            assert {
                "id",
                "keitaro_campaign_id",
                "name",
                "alias",
                "domain_id",
                "group_id",
                "traffic_source_id",
                "state",
                "publish_status",
                "published_at",
                "created_at",
                "updated_at",
            } <= campaign_columns
            assert "geo_code" not in campaign_columns
            assert "keitaro_offer_id" not in campaign_columns

            stream_columns = {column["name"] for column in inspector.get_columns("streams")}
            assert {
                "id",
                "campaign_id",
                "keitaro_stream_id",
                "name",
                "kind",
                "keitaro_type",
                "schema",
                "action_type",
                "action_payload",
                "geo_code",
                "filters",
                "sync_status",
                "created_at",
                "updated_at",
            } <= stream_columns

            offer_columns = {column["name"] for column in inspector.get_columns("streams_offers")}
            assert {
                "id",
                "stream_id",
                "keitaro_offer_id",
                "keitaro_offer_stream_id",
                "name",
                "weight",
                "is_weight_locked",
                "is_archived",
                "synced_weight",
                "synced_is_archived",
                "synced_is_weight_locked",
                "previous_weight",
                "previous_is_weight_locked",
                "sync_status",
                "created_at",
                "updated_at",
            } <= offer_columns

            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            assert version == "0006_offer_previous_pin"
    finally:
        engine.dispose()


@pytest.mark.integration
def test_alembic_0005_backfills_synced_offers(
    temp_database: str,
) -> None:
    """Проверить заполнение снимков состояния при миграции 0005."""
    backend_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["DATABASE_URL"] = temp_database

    def run_upgrade(revision: str) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            cwd=backend_root,
            env=environment,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr

    run_upgrade("0004_streams_offers")

    campaign_id = "11111111-1111-1111-1111-111111111111"
    stream_id = "22222222-2222-2222-2222-222222222222"
    synced_id = "33333333-3333-3333-3333-333333333333"
    removed_id = "44444444-4444-4444-4444-444444444444"
    pending_id = "55555555-5555-5555-5555-555555555555"

    sync_url = make_url(temp_database)
    engine = create_engine(sync_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO campaigns
                        (id, alias, name, domain_id, group_id, traffic_source_id,
                         state, publish_status)
                    VALUES
                        (:id, 'adrobot-test', 'Test', 1, 2, 3, 'active', 'published')
                    """
                ),
                {"id": campaign_id},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO streams
                        (id, campaign_id, name, kind, keitaro_type, schema,
                         action_type, sync_status)
                    VALUES
                        (:id, :campaign_id, 'Offers', 'offer', 'regular',
                         'landings', 'http', 'synced')
                    """
                ),
                {"id": stream_id, "campaign_id": campaign_id},
            )
            connection.execute(
                text(
                    """
                    INSERT INTO streams_offers
                        (id, stream_id, keitaro_offer_id, weight,
                         is_archived, is_weight_locked, sync_status)
                    VALUES
                        (:id, :stream_id, 10, 60, false, true, 'synced'),
                        (:removed_id, :stream_id, 11, 0, true, false, 'removed'),
                        (:pending_id, :stream_id, 12, 40, false, false, 'pending_create')
                    """
                ),
                {
                    "id": synced_id,
                    "removed_id": removed_id,
                    "pending_id": pending_id,
                    "stream_id": stream_id,
                },
            )

        run_upgrade("head")

        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            assert version == "0006_offer_previous_pin"

            synced = connection.execute(
                text(
                    """
                    SELECT synced_weight, synced_is_archived,
                           synced_is_weight_locked
                    FROM streams_offers WHERE id = :id
                    """
                ),
                {"id": synced_id},
            ).one()
            assert synced.synced_weight == 60
            assert synced.synced_is_archived is False
            assert synced.synced_is_weight_locked is True

            removed = connection.execute(
                text(
                    """
                    SELECT synced_weight, synced_is_archived,
                           synced_is_weight_locked
                    FROM streams_offers WHERE id = :id
                    """
                ),
                {"id": removed_id},
            ).one()
            assert removed.synced_weight == 0
            assert removed.synced_is_archived is True
            assert removed.synced_is_weight_locked is False

            pending = connection.execute(
                text(
                    """
                    SELECT synced_weight, synced_is_archived,
                           synced_is_weight_locked
                    FROM streams_offers WHERE id = :id
                    """
                ),
                {"id": pending_id},
            ).one()
            assert pending.synced_weight is None
            assert pending.synced_is_archived is None
            assert pending.synced_is_weight_locked is None
    finally:
        engine.dispose()
