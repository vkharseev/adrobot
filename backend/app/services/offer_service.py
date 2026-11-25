"""Сервис чтения глобальных Offers Keitaro."""

from __future__ import annotations

from app.clients.keitaro_protocol import KeitaroClientProtocol
from app.clients.keitaro_schemas import KeitaroOffer


class OfferService:
    """Получать и фильтровать глобальные Offers Keitaro."""

    def __init__(self, keitaro_client: KeitaroClientProtocol) -> None:
        self._keitaro = keitaro_client

    async def list_offers(self, search: str | None = None) -> list[KeitaroOffer]:
        """Вернуть Offers Keitaro с локальной фильтрацией по имени или ID."""
        offers = await self._keitaro.get_offers()
        needle = (search or "").strip().casefold()
        if needle:
            offers = [
                offer
                for offer in offers
                if needle in offer.name.casefold() or needle in str(offer.id)
            ]
        return sorted(offers, key=lambda offer: offer.id)

    async def get_offer(self, offer_id: int) -> KeitaroOffer:
        """Вернуть Offer Keitaro по ID."""
        return await self._keitaro.get_offer(offer_id)

    async def list_available_offers(
        self,
        attached_offer_ids: set[int],
        search: str | None = None,
    ) -> list[KeitaroOffer]:
        """Вернуть Offers Keitaro, ещё не привязанные к потоку."""
        offers = await self.list_offers(search)
        return [offer for offer in offers if offer.id not in attached_offer_ids]
