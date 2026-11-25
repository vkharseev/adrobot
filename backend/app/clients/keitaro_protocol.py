"""Общий интерфейс клиента Keitaro.

Протокол описывает методы, которые используют сервисы Adrobot. Реальный
HTTP-клиент и локальный in-memory имитатор реализуют один и тот же контракт,
поэтому переключение выполняется конфигурацией без изменения сервисов.
"""

from __future__ import annotations

from typing import Protocol

from app.clients.keitaro_schemas import (
    GroupType,
    KeitaroCampaign,
    KeitaroCampaignCreate,
    KeitaroDomain,
    KeitaroGroup,
    KeitaroOffer,
    KeitaroStream,
    KeitaroStreamAction,
    KeitaroStreamCreate,
    KeitaroStreamFilter,
    KeitaroStreamSchema,
    KeitaroStreamType,
    KeitaroStreamUpdate,
    KeitaroTrafficSource,
)


class KeitaroClientProtocol(Protocol):
    """Интерфейс клиента Keitaro, используемый сервисами Adrobot."""

    async def aclose(self) -> None:
        """Освободить ресурсы клиента."""
        ...

    async def get_campaigns(
        self,
        *,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[KeitaroCampaign]:
        """Получить список кампаний Keitaro."""
        ...

    async def get_campaign(self, campaign_id: int) -> KeitaroCampaign:
        """Получить кампанию Keitaro по ID."""
        ...

    async def create_campaign(self, payload: KeitaroCampaignCreate) -> KeitaroCampaign:
        """Создать кампанию в Keitaro."""
        ...

    async def get_campaign_streams(
        self,
        campaign_id: int,
        *,
        demo_fetch: bool = False,
    ) -> list[KeitaroStream]:
        """Получить потоки кампании Keitaro.

        ``demo_fetch`` включает тестовое демо-состояние Fetch в локальном
        клиенте; реальный клиент параметр игнорирует.
        """
        ...

    async def get_stream(self, stream_id: int) -> KeitaroStream:
        """Получить поток Keitaro по ID."""
        ...

    async def create_stream(self, payload: KeitaroStreamCreate) -> KeitaroStream:
        """Создать поток в Keitaro."""
        ...

    async def update_stream(
        self,
        stream_id: int,
        payload: KeitaroStreamUpdate,
    ) -> KeitaroStream:
        """Обновить поток Keitaro."""
        ...

    async def delete_stream(self, stream_id: int) -> KeitaroStream:
        """Переместить поток Keitaro в архив."""
        ...

    async def restore_stream(self, stream_id: int) -> KeitaroStream:
        """Восстановить поток Keitaro из архива."""
        ...

    async def get_stream_types(self) -> list[KeitaroStreamType]:
        """Получить справочник типов потоков Keitaro."""
        ...

    async def get_stream_schemas(self) -> list[KeitaroStreamSchema]:
        """Получить справочник схем потоков Keitaro."""
        ...

    async def get_stream_filters(self) -> list[KeitaroStreamFilter]:
        """Получить справочник доступных фильтров потоков Keitaro."""
        ...

    async def get_streams_actions(self) -> list[KeitaroStreamAction]:
        """Получить справочник доступных действий потоков Keitaro."""
        ...

    async def get_offers(self) -> list[KeitaroOffer]:
        """Получить глобальный список Offers Keitaro."""
        ...

    async def get_offer(self, offer_id: int) -> KeitaroOffer:
        """Получить глобальный Offer Keitaro по ID."""
        ...

    async def get_domains(self) -> list[KeitaroDomain]:
        """Получить список доменов Keitaro."""
        ...

    async def get_groups(
        self,
        group_type: GroupType = "campaigns",
    ) -> list[KeitaroGroup]:
        """Получить список групп Keitaro указанного типа."""
        ...

    async def get_traffic_sources(self) -> list[KeitaroTrafficSource]:
        """Получить список источников трафика Keitaro."""
        ...
