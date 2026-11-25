"""Тесты эндпоинта /health."""

from collections.abc import Callable
from typing import Any

import httpx


async def test_health_ok(
    client: httpx.AsyncClient,
    override_db_session: Callable[[Any], None],
    healthy_session: Any,
) -> None:
    """Вернуть 200, если Backend и PostgreSQL доступны."""
    override_db_session(healthy_session)

    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


async def test_health_reports_database_failure(
    client: httpx.AsyncClient,
    override_db_session: Callable[[Any], None],
    failing_session: Any,
) -> None:
    """Вернуть 503, если PostgreSQL недоступен."""
    override_db_session(failing_session)

    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
