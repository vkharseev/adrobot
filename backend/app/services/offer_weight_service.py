"""Расчёт и перераспределение весов Offers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, Decimal

from app.services.stream_errors import WeightDistributionError

WEIGHT_QUANT = Decimal("0.0001")
FULL_WEIGHT = Decimal("100")
ZERO = Decimal("0")


@dataclass(frozen=True, slots=True)
class WeightedOffer:
    """Минимальные данные Offer, необходимые для расчёта весов."""

    id: uuid.UUID
    weight: Decimal
    is_weight_locked: bool = False
    is_archived: bool = False


def redistribute_weights(offers: list[WeightedOffer]) -> dict[uuid.UUID, Decimal]:
    """Перераспределить веса активных Offers.

    Зафиксированные веса сохраняются. Остаток до 100% равномерно
    распределяется между активными незафиксированными Offers с точностью
    до 0.0001. Архивированные Offers получают вес 0.
    """
    _validate_weights(offers)
    active = [offer for offer in offers if not offer.is_archived]
    if not active:
        return {offer.id: ZERO for offer in offers}

    pinned = [offer for offer in active if offer.is_weight_locked]
    unpinned = [offer for offer in active if not offer.is_weight_locked]
    pinned_total = sum((offer.weight for offer in pinned), ZERO)
    if pinned_total > FULL_WEIGHT:
        raise WeightDistributionError("Сумма зафиксированных весов не может превышать 100%")

    result = {offer.id: ZERO for offer in offers}
    for offer in pinned:
        result[offer.id] = offer.weight

    if not unpinned:
        return result

    free_weight = FULL_WEIGHT - pinned_total
    if free_weight < ZERO:
        raise WeightDistributionError("Недостаточно свободного веса для активных Offers")
    _distribute_equal(unpinned, free_weight, result)
    return result


def to_keitaro_shares(offers: list[WeightedOffer]) -> dict[uuid.UUID, int]:
    """Преобразовать локальные веса в целочисленные share Keitaro.

    Зафиксированные веса округляются независимо и не перераспределяются.
    Свободный целочисленный остаток распределяется между незафиксированными
    активными Offers методом наибольших остатков.
    """
    _validate_weights(offers)
    active = [offer for offer in offers if not offer.is_archived]
    if not active:
        return {}

    total = sum((offer.weight for offer in active), ZERO)
    if total > FULL_WEIGHT:
        raise WeightDistributionError("Сумма активных весов не может превышать 100%")
    target = int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    pinned = [offer for offer in active if offer.is_weight_locked]
    unpinned = [offer for offer in active if not offer.is_weight_locked]
    shares: dict[uuid.UUID, int] = {}
    pinned_total = 0
    for offer in pinned:
        share = _round_share(offer.weight)
        shares[offer.id] = share
        pinned_total += share

    if not unpinned:
        return shares

    remaining = target - pinned_total
    if remaining < 0:
        raise WeightDistributionError(
            "Сумма зафиксированных весов превышает доступный целочисленный итог"
        )
    unpinned_shares = _largest_remainder(unpinned, remaining)
    for offer, share in zip(unpinned, unpinned_shares, strict=True):
        shares[offer.id] = share
    return shares


def _distribute_equal(
    offers: list[WeightedOffer],
    total: Decimal,
    result: dict[uuid.UUID, Decimal],
) -> None:
    """Распределить total поровну с точностью до 0.0001."""
    if not offers:
        return
    if total <= ZERO:
        for offer in offers:
            result[offer.id] = ZERO
        return

    base = (total / len(offers)).quantize(WEIGHT_QUANT, rounding=ROUND_DOWN)
    units = int((total - base * len(offers)) / WEIGHT_QUANT)
    units = max(0, min(units, len(offers)))
    for index, offer in enumerate(offers):
        result[offer.id] = base + (WEIGHT_QUANT if index < units else ZERO)


def _largest_remainder(offers: list[WeightedOffer], target: int) -> list[int]:
    """Распределить target целых процентов методом наибольших остатков."""
    if not offers:
        return []
    if target <= 0:
        return [0 for _ in offers]

    weights_total = sum((offer.weight for offer in offers), ZERO)
    if weights_total <= ZERO:
        base, extra = divmod(target, len(offers))
        return [base + (1 if index < extra else 0) for index in range(len(offers))]

    floors: list[int] = []
    fractions: list[tuple[Decimal, int]] = []
    for index, offer in enumerate(offers):
        floor = int(offer.weight.to_integral_value(rounding=ROUND_FLOOR))
        floors.append(floor)
        fractions.append((offer.weight - Decimal(floor), index))

    remaining = target - sum(floors)
    if remaining < 0:
        raise WeightDistributionError("Не удалось корректно округлить веса Offers")
    if remaining > len(offers):
        base, extra = divmod(remaining, len(offers))
        floors = [floor + base for floor in floors]
        remaining = extra
    for _, index in sorted(fractions, key=lambda item: (-item[0], item[1]))[:remaining]:
        floors[index] += 1
    return floors


def _round_share(weight: Decimal) -> int:
    """Округлить вес до целого процента Keitaro."""
    share = int(weight.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if share < 0 or share > 100:
        raise WeightDistributionError("Вес Offer должен находиться в диапазоне 0–100")
    return share


def _validate_weights(offers: list[WeightedOffer]) -> None:
    """Проверить корректность входных весов."""
    for offer in offers:
        if offer.weight < ZERO or offer.weight > FULL_WEIGHT:
            raise WeightDistributionError("Вес Offer должен находиться в диапазоне 0–100")
