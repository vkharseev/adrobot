"""Тесты получения списка локальных кампаний."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import httpx

from app.models import Campaign
from app.models.enums import PublishStatus


async def test_list_campaigns_empty(
    client: httpx.AsyncClient,
    override_campaign_db: None,
) -> None:
    """Возвращать пустой список, если кампаний нет."""
    response = await client.get("/campaigns")

    assert response.status_code == 200
    assert response.json() == []


async def test_list_campaigns_returns_local_campaigns(
    client: httpx.AsyncClient,
    override_campaign_db: None,
    campaign_factory: Callable[..., Awaitable[Campaign]],
) -> None:
    """Возвращать локальные кампании с их статусами публикации."""
    first = await campaign_factory(name="First")
    second = await campaign_factory(
        name="Second",
        publish_status=PublishStatus.PUBLISHED.value,
        keitaro_campaign_id=777,
    )

    response = await client.get("/campaigns")

    assert response.status_code == 200
    data = response.json()
    assert {item["id"] for item in data} == {str(first.id), str(second.id)}
    by_id = {item["id"]: item for item in data}
    assert by_id[str(first.id)]["name"] == "First"
    assert by_id[str(first.id)]["publish_status"] == PublishStatus.DRAFT.value
    assert by_id[str(second.id)]["publish_status"] == PublishStatus.PUBLISHED.value
    assert by_id[str(second.id)]["keitaro_campaign_id"] == 777
    assert "streams" not in by_id[str(first.id)]
