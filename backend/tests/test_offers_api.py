"""Тесты API выбора Offers Keitaro."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.clients.keitaro_errors import (
    KeitaroHTTPError,
    KeitaroResponseError,
    KeitaroTimeoutError,
    KeitaroTransportError,
)
from app.clients.keitaro_schemas import KeitaroOffer
from app.main import app


async def test_list_offers(
    client: httpx.AsyncClient,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_offer_factory: Any,
) -> None:
    """Возвращать все Offers, отсортированные по ID."""
    fake_keitaro.offers = [
        keitaro_offer_factory(20, name="Beta"),
        keitaro_offer_factory(10, name="Alpha"),
    ]

    response = await client.get("/offers")

    assert response.status_code == 200
    data = response.json()
    assert [item["id"] for item in data] == [10, 20]
    assert data[0]["name"] == "Alpha"
    assert data[0]["country"] == ["US"]
    assert fake_keitaro.get_offers_calls == 1


async def test_list_offers_search_by_name(
    client: httpx.AsyncClient,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_offer_factory: Any,
) -> None:
    """Искать Offers по имени без учёта регистра."""
    fake_keitaro.offers = [
        keitaro_offer_factory(1, name="Alpha Offer"),
        keitaro_offer_factory(2, name="Beta Offer"),
    ]

    response = await client.get("/offers", params={"search": "alpha"})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [1]


async def test_list_offers_search_by_id(
    client: httpx.AsyncClient,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_offer_factory: Any,
) -> None:
    """Искать Offers по вхождению в ID."""
    fake_keitaro.offers = [
        keitaro_offer_factory(7, name="Seven"),
        keitaro_offer_factory(10, name="Ten"),
        keitaro_offer_factory(100, name="Hundred"),
    ]

    response = await client.get("/offers", params={"search": "10"})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [10, 100]


async def test_list_offers_blank_search_returns_all(
    client: httpx.AsyncClient,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_offer_factory: Any,
) -> None:
    """Не фильтровать список при пустом поиске."""
    fake_keitaro.offers = [
        keitaro_offer_factory(1, name="One"),
        keitaro_offer_factory(2, name="Two"),
    ]

    response = await client.get("/offers", params={"search": "   "})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [1, 2]


async def test_get_offer(
    client: httpx.AsyncClient,
    override_keitaro: None,
    fake_keitaro: Any,
    keitaro_offer_factory: Any,
) -> None:
    """Возвращать Offer по ID."""
    offer: KeitaroOffer = keitaro_offer_factory(15, name="Selected")
    fake_keitaro.offer_by_id = {15: offer}

    response = await client.get("/offers/15")

    assert response.status_code == 200
    assert response.json()["id"] == 15
    assert response.json()["name"] == "Selected"
    assert fake_keitaro.get_offer_calls == [15]


async def test_get_offer_not_found(
    client: httpx.AsyncClient,
    override_keitaro: None,
    fake_keitaro: Any,
) -> None:
    """Возвращать 404, если Offer отсутствует в Keitaro."""
    response = await client.get("/offers/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Объект не найден в Keitaro"


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (
            KeitaroHTTPError(
                "Keitaro error",
                method="GET",
                path="/offers",
                status_code=500,
                error_message="Internal error",
            ),
            502,
        ),
        (
            KeitaroTimeoutError(
                "timeout",
                method="GET",
                path="/offers",
                unknown_outcome=False,
            ),
            504,
        ),
        (
            KeitaroTransportError(
                "network",
                method="GET",
                path="/offers",
                unknown_outcome=False,
            ),
            502,
        ),
        (
            KeitaroResponseError(
                "invalid",
                method="GET",
                path="/offers",
                unknown_outcome=False,
            ),
            502,
        ),
    ],
)
async def test_list_offers_keitaro_errors(
    client: httpx.AsyncClient,
    override_keitaro: None,
    fake_keitaro: Any,
    error: Exception,
    expected_status: int,
) -> None:
    """Преобразовывать ошибки Keitaro в HTTP-ответы Adrobot."""
    fake_keitaro.get_offers_error = error

    response = await client.get("/offers")

    assert response.status_code == expected_status
    assert "detail" in response.json()


async def test_offers_require_keitaro_configuration(
    client: httpx.AsyncClient,
) -> None:
    """Возвращать 503, если Keitaro не настроен."""
    app.state.keitaro_client = None

    response = await client.get("/offers")

    assert response.status_code == 503
    assert "detail" in response.json()
