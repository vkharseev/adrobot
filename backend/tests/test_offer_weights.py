"""Тесты распределения весов Offers."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.services.offer_weight_service import (
    WeightedOffer,
    redistribute_weights,
    to_keitaro_shares,
)
from app.services.stream_errors import WeightDistributionError


def _offer(
    suffix: int,
    weight: str,
    *,
    locked: bool = False,
    archived: bool = False,
) -> WeightedOffer:
    return WeightedOffer(
        id=uuid.UUID(int=suffix),
        weight=Decimal(weight),
        is_weight_locked=locked,
        is_archived=archived,
    )


def test_redistribute_four_offers_equally() -> None:
    offers = [_offer(index, "0") for index in range(1, 5)]

    result = redistribute_weights(offers)

    assert list(result.values()) == [Decimal("25.0000")] * 4


def test_redistribute_three_offers_with_rounding() -> None:
    offers = [_offer(index, "0") for index in range(1, 4)]

    result = redistribute_weights(offers)
    weights = list(result.values())

    assert weights == [
        Decimal("33.3334"),
        Decimal("33.3333"),
        Decimal("33.3333"),
    ]
    assert sum(weights) == Decimal("100.0000")


def test_redistribute_preserves_pinned_weights() -> None:
    offers = [
        _offer(1, "40", locked=True),
        _offer(2, "0"),
        _offer(3, "0"),
    ]

    result = redistribute_weights(offers)

    assert result[offers[0].id] == Decimal("40")
    assert result[offers[1].id] == Decimal("30.0000")
    assert result[offers[2].id] == Decimal("30.0000")


def test_redistribute_all_pinned_does_not_change_weights() -> None:
    offers = [
        _offer(1, "40", locked=True),
        _offer(2, "30", locked=True),
    ]

    result = redistribute_weights(offers)

    assert result[offers[0].id] == Decimal("40")
    assert result[offers[1].id] == Decimal("30")


def test_redistribute_rejects_pinned_over_100() -> None:
    offers = [
        _offer(1, "70", locked=True),
        _offer(2, "40", locked=True),
        _offer(3, "0"),
    ]

    with pytest.raises(WeightDistributionError):
        redistribute_weights(offers)


def test_redistribute_archived_offer_gets_zero() -> None:
    offers = [
        _offer(1, "0"),
        _offer(2, "50", archived=True),
    ]

    result = redistribute_weights(offers)

    assert result[offers[0].id] == Decimal("100.0000")
    assert result[offers[1].id] == Decimal("0")


def test_redistribute_no_active_offers() -> None:
    offers = [_offer(1, "50", archived=True)]

    result = redistribute_weights(offers)

    assert result[offers[0].id] == Decimal("0")


def test_to_keitaro_shares_three_offers() -> None:
    offers = [
        _offer(1, "33.3334"),
        _offer(2, "33.3333"),
        _offer(3, "33.3333"),
    ]

    shares = to_keitaro_shares(offers)

    assert list(shares.values()) == [34, 33, 33]
    assert sum(shares.values()) == 100


def test_to_keitaro_shares_preserves_pinned_integer() -> None:
    offers = [
        _offer(1, "40", locked=True),
        _offer(2, "30"),
        _offer(3, "30"),
    ]

    shares = to_keitaro_shares(offers)

    assert shares[offers[0].id] == 40
    assert shares[offers[1].id] == 30
    assert shares[offers[2].id] == 30


def test_to_keitaro_shares_all_pinned() -> None:
    offers = [
        _offer(1, "40", locked=True),
        _offer(2, "30", locked=True),
    ]

    shares = to_keitaro_shares(offers)

    assert shares == {offers[0].id: 40, offers[1].id: 30}


def test_to_keitaro_shares_skips_archived() -> None:
    offers = [
        _offer(1, "100"),
        _offer(2, "0", archived=True),
    ]

    shares = to_keitaro_shares(offers)

    assert shares == {offers[0].id: 100}


def test_to_keitaro_shares_rejects_invalid_total() -> None:
    offers = [
        _offer(1, "60"),
        _offer(2, "50"),
    ]

    with pytest.raises(WeightDistributionError):
        to_keitaro_shares(offers)
