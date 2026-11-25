"""Локальная in-memory имитация Keitaro Admin API.

Клиент используется для разработки и ручной проверки Frontend без
доступного Keitaro. HTTP-запросы не выполняются: кампании, потоки и
связи Offers хранятся в памяти процесса и сбрасываются при перезапуске
Backend.

Контракты запросов и ответов совпадают с ``KeitaroClient``. Ошибочные
сценарии ограничены подтверждёнными 404 для отсутствующих сущностей;
таймауты и HTTP 5xx не имитируются и проверяются тестами Frontend через
mock-ответы.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import NoReturn

from app.clients.keitaro_errors import KeitaroHTTPError
from app.clients.keitaro_schemas import (
    GroupType,
    KeitaroCampaign,
    KeitaroCampaignCreate,
    KeitaroDomain,
    KeitaroFilter,
    KeitaroFilterRequest,
    KeitaroGroup,
    KeitaroOffer,
    KeitaroOfferStream,
    KeitaroOfferStreamRequest,
    KeitaroStream,
    KeitaroStreamAction,
    KeitaroStreamCreate,
    KeitaroStreamFilter,
    KeitaroStreamSchema,
    KeitaroStreamType,
    KeitaroStreamUpdate,
    KeitaroTrafficSource,
)

logger = logging.getLogger(__name__)

# Демо-сценарий для ручной проверки Fetch Streams from KT.
# При включённом KEITARO_LOCAL_DEMO_FETCH Fetch для любой кампании
# возвращает Offers 107–109 в первом потоке Offers.
DEMO_FETCH_OFFER_IDS = (107, 108, 109)
DEMO_FETCH_OFFER_SHARES = (34, 33, 33)


class KeitaroClientLocal:
    """Имитировать Keitaro Admin API в памяти процесса."""

    def __init__(self, *, demo_fetch: bool = False) -> None:
        """Создать пустое хранилище и предзаполненные справочники."""
        self._demo_fetch = demo_fetch
        self._lock = asyncio.Lock()
        self._campaigns: dict[int, KeitaroCampaign] = {}
        self._streams: dict[int, KeitaroStream] = {}
        self._offers: dict[int, KeitaroOffer] = _seed_offers()
        self._next_campaign_id = 1001
        self._next_stream_id = 5001
        self._next_offer_link_id = 70001
        self._next_filter_id = 90001
        logger.info(
            "Создан локальный KeitaroClient: данные хранятся в памяти "
            "и сбрасываются при перезапуске Backend"
        )

    async def aclose(self) -> None:
        """Освободить ресурсы; локальному клиенту они не нужны."""

    async def get_campaigns(
        self,
        *,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[KeitaroCampaign]:
        """Вернуть кампании с поддержкой offset/limit."""
        async with self._lock:
            campaigns = [
                campaign.model_copy(deep=True)
                for campaign in sorted(
                    self._campaigns.values(),
                    key=lambda item: item.id,
                )
            ]
        start = max(offset or 0, 0)
        if limit is None:
            return campaigns[start:]
        return campaigns[start : start + max(limit, 0)]

    async def get_campaign(self, campaign_id: int) -> KeitaroCampaign:
        """Вернуть кампанию по ID."""
        async with self._lock:
            return self._campaign(campaign_id).model_copy(deep=True)

    async def create_campaign(self, payload: KeitaroCampaignCreate) -> KeitaroCampaign:
        """Создать кампанию в локальном хранилище."""
        async with self._lock:
            campaign_id = self._next_campaign_id
            self._next_campaign_id += 1
            now = _now()
            campaign = KeitaroCampaign(
                id=campaign_id,
                name=payload.name,
                alias=payload.alias,
                type="campaign",
                state="active",
                domain_id=payload.domain_id,
                group_id=_parse_optional_int(payload.group_id),
                traffic_source_id=payload.traffic_source_id,
                created_at=now,
                updated_at=now,
            )
            self._campaigns[campaign_id] = campaign
            logger.debug(
                "Локальный Keitaro: создана кампания id=%s alias=%s",
                campaign_id,
                campaign.alias,
            )
            return campaign.model_copy(deep=True)

    async def get_campaign_streams(
        self,
        campaign_id: int,
        *,
        demo_fetch: bool = False,
    ) -> list[KeitaroStream]:
        """Вернуть потоки кампании."""
        async with self._lock:
            if demo_fetch and self._demo_fetch:
                self._prepare_demo_fetch_state(campaign_id)
            self._campaign(campaign_id)
            return [
                stream.model_copy(deep=True)
                for stream in sorted(
                    self._streams.values(),
                    key=lambda item: (item.position or 0, item.id),
                )
                if stream.campaign_id == campaign_id
            ]

    async def get_stream(self, stream_id: int) -> KeitaroStream:
        """Вернуть поток по ID."""
        async with self._lock:
            return self._stream(stream_id).model_copy(deep=True)

    async def create_stream(self, payload: KeitaroStreamCreate) -> KeitaroStream:
        """Создать поток кампании."""
        async with self._lock:
            self._campaign(payload.campaign_id)
            stream_id = self._next_stream_id
            self._next_stream_id += 1
            position = (
                sum(
                    1
                    for stream in self._streams.values()
                    if stream.campaign_id == payload.campaign_id
                )
                + 1
            )
            stream = KeitaroStream(
                id=stream_id,
                campaign_id=payload.campaign_id,
                type=payload.type,
                name=payload.name,
                position=payload.position or position,
                weight=payload.weight,
                state=payload.state or "active",
                stream_schema=payload.stream_schema,
                action_type=payload.action_type,
                action_payload=payload.action_payload,
                action_options=payload.action_options,
                filters=self._build_filters(stream_id, payload.filters),
                offers=self._build_offer_links(stream_id, payload.offers),
                filter_or=payload.filter_or,
                collect_clicks=payload.collect_clicks,
                offer_selection=payload.offer_selection,
                comments=payload.comments,
                updated_at=_now(),
            )
            self._streams[stream_id] = stream
            logger.debug(
                "Локальный Keitaro: создан поток id=%s кампании %s",
                stream_id,
                payload.campaign_id,
            )
            return stream.model_copy(deep=True)

    async def update_stream(
        self,
        stream_id: int,
        payload: KeitaroStreamUpdate,
    ) -> KeitaroStream:
        """Обновить поток и заменить переданные массивы."""
        async with self._lock:
            current = self._stream(stream_id)
            updated = current.model_copy(deep=True)
            fields = payload.model_dump(exclude_unset=True)

            if "offers" in fields:
                if fields["offers"] is not None:
                    existing = {offer.offer_id: offer for offer in current.offers}
                    updated.offers = self._build_offer_links(
                        stream_id,
                        payload.offers or [],
                        existing=existing,
                    )
                fields.pop("offers", None)

            if "filters" in fields:
                if fields["filters"] is not None:
                    updated.filters = self._build_filters(
                        stream_id,
                        payload.filters or [],
                    )
                fields.pop("filters", None)

            campaign_id = fields.get("campaign_id")
            if campaign_id is not None:
                self._campaign(campaign_id)

            for field, value in fields.items():
                if value is not None:
                    setattr(updated, field, value)

            updated.updated_at = _now()
            self._streams[stream_id] = updated
            logger.debug(
                "Локальный Keitaro: обновлён поток id=%s (%s)",
                stream_id,
                ", ".join(sorted(fields)) or "offers/filters",
            )
            return updated.model_copy(deep=True)

    async def delete_stream(self, stream_id: int) -> KeitaroStream:
        """Переместить поток в архив (state=deleted)."""
        async with self._lock:
            stream = self._stream(stream_id).model_copy(deep=True)
            stream.state = "deleted"
            stream.updated_at = _now()
            self._streams[stream_id] = stream
            return stream.model_copy(deep=True)

    async def restore_stream(self, stream_id: int) -> KeitaroStream:
        """Восстановить поток из архива."""
        async with self._lock:
            stream = self._stream(stream_id).model_copy(deep=True)
            stream.state = "active"
            stream.updated_at = _now()
            self._streams[stream_id] = stream
            return stream.model_copy(deep=True)

    async def get_stream_types(self) -> list[KeitaroStreamType]:
        """Вернуть справочник типов потоков."""
        return [
            KeitaroStreamType(value="regular", name="Regular"),
            KeitaroStreamType(value="default", name="Default"),
            KeitaroStreamType(value="forced", name="Forced"),
        ]

    async def get_stream_schemas(self) -> list[KeitaroStreamSchema]:
        """Вернуть справочник схем потоков."""
        return [
            KeitaroStreamSchema(
                value="landings",
                name="Landing pages & offers",
                description="Split of landing pages or offers",
            ),
            KeitaroStreamSchema(
                value="redirect",
                name="Direct URL",
                description="Direct redirect",
            ),
            KeitaroStreamSchema(
                value="action",
                name="Action",
                description="Perform action",
            ),
        ]

    async def get_stream_filters(self) -> list[KeitaroStreamFilter]:
        """Вернуть справочник фильтров потоков."""
        return [
            KeitaroStreamFilter(
                value="country",
                tooltip="Country",
                modes={"accept": "IS", "reject": "IS NOT"},
                group="filters.groups.geo",
                defaults="",
            ),
            KeitaroStreamFilter(
                value="device",
                tooltip="Device",
                modes={"accept": "IS", "reject": "IS NOT"},
                group="filters.groups.tech",
                defaults="",
            ),
        ]

    async def get_streams_actions(self) -> list[KeitaroStreamAction]:
        """Вернуть справочник действий потоков."""
        return [
            KeitaroStreamAction(
                key="http",
                name="HttpRedirect",
                field="url",
                type="redirect",
                description="Redirect to URL",
            )
        ]

    async def get_offers(self) -> list[KeitaroOffer]:
        """Вернуть предзаполненный список глобальных Offers."""
        async with self._lock:
            return [
                offer.model_copy(deep=True)
                for offer in sorted(self._offers.values(), key=lambda item: item.id)
            ]

    async def get_offer(self, offer_id: int) -> KeitaroOffer:
        """Вернуть глобальный Offer по ID."""
        async with self._lock:
            offer = self._offers.get(offer_id)
            if offer is None:
                self._raise_not_found("offers", offer_id, method="GET")
            return offer.model_copy(deep=True)

    async def get_domains(self) -> list[KeitaroDomain]:
        """Вернуть локальный справочник доменов."""
        return [
            KeitaroDomain(id=1, name="https://example.keitaro.local", state="active"),
            KeitaroDomain(id=2, name="https://tracker.example", state="active"),
        ]

    async def get_groups(
        self,
        group_type: GroupType = "campaigns",
    ) -> list[KeitaroGroup]:
        """Вернуть локальный справочник групп."""
        return [
            KeitaroGroup(id=1, name="Default", type=group_type, position=1),
            KeitaroGroup(id=2, name="Local", type=group_type, position=2),
        ]

    async def get_traffic_sources(self) -> list[KeitaroTrafficSource]:
        """Вернуть локальный справочник источников трафика."""
        return [
            KeitaroTrafficSource(id=1, name="Direct", state="active"),
            KeitaroTrafficSource(id=2, name="Test source", state="active"),
        ]

    def _prepare_demo_fetch_state(self, campaign_id: int) -> None:
        """Подготовить демо-состояние Fetch для любой кампании."""
        now = _now()
        if campaign_id not in self._campaigns:
            self._campaigns[campaign_id] = KeitaroCampaign(
                id=campaign_id,
                name=f"Demo Campaign {campaign_id}",
                alias=f"demo-fetch-{campaign_id}",
                type="campaign",
                state="active",
                domain_id=1813,
                group_id=10332,
                traffic_source_id=836,
                created_at=now,
                updated_at=now,
            )

        streams = sorted(
            (stream for stream in self._streams.values() if stream.campaign_id == campaign_id),
            key=lambda item: (item.position or 0, item.id),
        )
        offer_stream = next(
            (stream for stream in streams if self._is_offer_stream(stream)),
            None,
        )
        if offer_stream is None:
            stream_id = self._next_stream_id
            self._next_stream_id += 1
            position = (streams[-1].position or len(streams)) + 1 if streams else 1
            offer_stream = KeitaroStream(
                id=stream_id,
                campaign_id=campaign_id,
                type="regular",
                name="Offers",
                position=position,
                weight=100,
                state="active",
                stream_schema="landings",
                action_type="http",
                action_payload=None,
                filters=[],
                offers=[],
                updated_at=now,
            )
            self._streams[stream_id] = offer_stream

        updated = offer_stream.model_copy(deep=True)
        existing = {offer.offer_id: offer for offer in updated.offers}
        offer_links: list[KeitaroOfferStream] = []
        for offer_id, share in zip(
            DEMO_FETCH_OFFER_IDS,
            DEMO_FETCH_OFFER_SHARES,
            strict=True,
        ):
            previous = existing.get(offer_id)
            if previous is not None and previous.id is not None:
                link_id = previous.id
                created_at = previous.created_at
            else:
                link_id = self._next_offer_link_id
                self._next_offer_link_id += 1
                created_at = now
            offer_links.append(
                KeitaroOfferStream(
                    id=link_id,
                    stream_id=updated.id,
                    offer_id=offer_id,
                    state="active",
                    share=share,
                    created_at=created_at,
                    updated_at=now,
                )
            )
        updated.offers = offer_links
        updated.updated_at = now
        self._streams[updated.id] = updated
        logger.info(
            "Локальный Keitaro: демо-Fetch обновил Offers %s потока %s кампании %s",
            list(DEMO_FETCH_OFFER_IDS),
            updated.id,
            campaign_id,
        )

    @staticmethod
    def _is_offer_stream(stream: KeitaroStream) -> bool:
        """Проверить, что удалённый поток предназначен для Offers."""
        return stream.stream_schema == "landings" and stream.action_type == "http"

    def _campaign(self, campaign_id: int) -> KeitaroCampaign:
        """Найти кампанию или поднять 404."""
        campaign = self._campaigns.get(campaign_id)
        if campaign is None:
            self._raise_not_found("campaigns", campaign_id, method="GET")
        return campaign

    def _stream(self, stream_id: int) -> KeitaroStream:
        """Найти поток или поднять 404."""
        stream = self._streams.get(stream_id)
        if stream is None:
            self._raise_not_found("streams", stream_id, method="GET")
        return stream

    def _build_offer_links(
        self,
        stream_id: int,
        requests: list[KeitaroOfferStreamRequest],
        *,
        existing: dict[int, KeitaroOfferStream] | None = None,
    ) -> list[KeitaroOfferStream]:
        """Построить связи Offers, сохранив ID существующих связей."""
        previous_by_offer = existing or {}
        seen: set[int] = set()
        now = _now()
        links: list[KeitaroOfferStream] = []
        for request in requests:
            if request.offer_id not in self._offers:
                self._raise_not_found("offers", request.offer_id, method="GET")
            if request.offer_id in seen:
                raise KeitaroHTTPError(
                    f"Offer {request.offer_id} уже добавлен в поток",
                    method="PUT",
                    path=f"/streams/{stream_id}",
                    status_code=422,
                    error_message="Duplicate offer",
                )
            seen.add(request.offer_id)
            previous = previous_by_offer.get(request.offer_id)
            if previous is not None and previous.id is not None:
                link_id = previous.id
            else:
                link_id = self._next_offer_link_id
                self._next_offer_link_id += 1
            links.append(
                KeitaroOfferStream(
                    id=link_id,
                    stream_id=stream_id,
                    offer_id=request.offer_id,
                    state=request.state or (previous.state if previous else "active"),
                    share=request.share,
                    created_at=previous.created_at if previous else now,
                    updated_at=now,
                )
            )
        return links

    def _build_filters(
        self,
        stream_id: int,
        requests: list[KeitaroFilterRequest],
    ) -> list[KeitaroFilter]:
        """Построить фильтры потока с локальными ID."""
        filters: list[KeitaroFilter] = []
        for request in requests:
            filter_id = request.id
            if filter_id is None:
                filter_id = self._next_filter_id
                self._next_filter_id += 1
            filters.append(
                KeitaroFilter(
                    id=filter_id,
                    stream_id=stream_id,
                    name=request.name,
                    mode=request.mode,
                    payload=list(request.payload),
                )
            )
        return filters

    @staticmethod
    def _raise_not_found(resource: str, item_id: int, *, method: str) -> NoReturn:
        """Поднять подтверждённую HTTP 404."""
        path = f"/{resource}/{item_id}"
        raise KeitaroHTTPError(
            f"Keitaro API вернул HTTP 404: {method} {path}",
            method=method,
            path=path,
            status_code=404,
            error_message="Entity not found",
        )


def _now() -> str:
    """Вернуть текущее время в формате ISO 8601."""
    return datetime.now(UTC).isoformat()


def _parse_optional_int(value: str | None) -> int | None:
    """Преобразовать строковый ID в целое число, если это возможно."""
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _seed_offers() -> dict[int, KeitaroOffer]:
    """Создать предзаполненный набор глобальных Offers."""
    rows: list[tuple[int, str, list[str]]] = [
        (101, "Miaflow [BEAUTY-RO-BE_0009]", ["RO"]),
        (102, "Miaflow [BEAUTY-RO-BE_0008]", ["RO"]),
        (103, "FitoMishki [Weight Loss-CO-DT_0309]", ["CO"]),
        (104, "Oxys [BEAUTY-CL-BE_0155]", ["CL"]),
        (105, "Keto Light [Weight Loss-US_0101]", ["US"]),
        (106, "Goji Berry [BEAUTY-DE_0042]", ["DE"]),
        (107, "Slim Tea [WEIGHT-GB_0077]", ["GB"]),
        (108, "Collagen Plus [BEAUTY-AU_0031]", ["AU"]),
        (109, "Detox Pro [HEALTH-CA_0056]", ["CA"]),
        (110, "Vision Max [HEALTH-ES_0018]", ["ES"]),
    ]
    now = _now()
    return {
        offer_id: KeitaroOffer(
            id=offer_id,
            name=name,
            group_id=1,
            state="active",
            action_type="http",
            action_payload=f"https://offer-{offer_id}.example.com",
            country=countries,
            notes="Локальный тестовый Offer",
            created_at=now,
            updated_at=now,
        )
        for offer_id, name, countries in rows
    }
