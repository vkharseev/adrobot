"""Сопоставление локальных и удалённых потоков Keitaro."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.clients.keitaro_schemas import (
    KeitaroFilterRequest,
    KeitaroOfferStreamRequest,
    KeitaroStream,
    KeitaroStreamCreate,
)
from app.models.enums import StreamKind, SyncStatus
from app.models.stream import Stream, StreamOffer
from app.services.offer_weight_service import (
    WeightedOffer,
    redistribute_weights,
    to_keitaro_shares,
)

GEO_ACTION_PAYLOAD = "https://google.com"
COUNTRY_FILTER = "country"


def infer_remote_stream_kind(remote_stream: KeitaroStream) -> StreamKind | None:
    """Определить тип потока Adrobot по данным Keitaro."""
    if remote_stream.stream_schema == "landings":
        return StreamKind.OFFER
    if (
        remote_stream.stream_schema == "redirect"
        and remote_stream.action_type == "http"
        and remote_stream.action_payload == GEO_ACTION_PAYLOAD
        and country_code(remote_stream) is not None
    ):
        return StreamKind.GEO
    return None


def country_code(remote_stream: KeitaroStream) -> str | None:
    """Извлечь первый GEO-код из фильтра страны Keitaro."""
    for stream_filter in remote_stream.filters:
        if (
            stream_filter.name == COUNTRY_FILTER
            and stream_filter.mode == "accept"
            and stream_filter.payload
        ):
            code = str(stream_filter.payload[0]).strip().upper()
            if len(code) == 2:
                return code
    return None


def match_remote_streams(
    local_stream: Stream,
    remote_streams: list[KeitaroStream],
) -> list[KeitaroStream]:
    """Найти удалённые потоки, соответствующие локальному потоку."""
    if local_stream.keitaro_stream_id is not None:
        exact = [
            remote
            for remote in remote_streams
            if remote.id == local_stream.keitaro_stream_id
            and infer_remote_stream_kind(remote) == StreamKind(local_stream.kind)
        ]
        if exact:
            return exact

    if local_stream.kind == StreamKind.GEO.value:
        return [
            remote
            for remote in remote_streams
            if remote.stream_schema == "redirect"
            and remote.action_type == "http"
            and remote.action_payload == GEO_ACTION_PAYLOAD
            and local_stream.geo_code is not None
            and _remote_has_country(remote, local_stream.geo_code)
        ]
    return [
        remote
        for remote in remote_streams
        if remote.stream_schema == "landings" and remote.action_type == "http"
    ]


def serialize_filters(remote_stream: KeitaroStream) -> list[dict[str, Any]]:
    """Преобразовать фильтры Keitaro в локальный JSONB-формат."""
    result: list[dict[str, Any]] = []
    for stream_filter in remote_stream.filters:
        if stream_filter.mode not in {"accept", "reject"}:
            continue
        result.append(
            {
                "name": stream_filter.name,
                "mode": stream_filter.mode,
                "payload": list(stream_filter.payload),
            }
        )
    return result


def apply_remote_stream(local_stream: Stream, remote_stream: KeitaroStream) -> None:
    """Обновить локальные параметры потока из ответа Keitaro."""
    local_stream.keitaro_stream_id = remote_stream.id
    local_stream.name = remote_stream.name
    if remote_stream.type:
        local_stream.keitaro_type = remote_stream.type
    if remote_stream.stream_schema in {"landings", "redirect", "action"}:
        local_stream.stream_schema = remote_stream.stream_schema
    if remote_stream.action_type:
        local_stream.action_type = remote_stream.action_type
    local_stream.action_payload = remote_stream.action_payload
    local_stream.filters = serialize_filters(remote_stream)
    if local_stream.kind == StreamKind.GEO.value:
        geo_code = country_code(remote_stream)
        if geo_code is not None:
            local_stream.geo_code = geo_code


def create_stream_from_remote(
    campaign_id: uuid.UUID,
    remote_stream: KeitaroStream,
    kind: StreamKind,
) -> Stream:
    """Создать локальную запись нового удалённого потока."""
    local_stream = Stream(
        id=uuid.uuid4(),
        campaign_id=campaign_id,
        keitaro_stream_id=remote_stream.id,
        name=remote_stream.name,
        kind=kind.value,
        keitaro_type=remote_stream.type or "regular",
        stream_schema=remote_stream.stream_schema or "landings",
        action_type=remote_stream.action_type or "http",
        action_payload=remote_stream.action_payload,
        geo_code=country_code(remote_stream) if kind is StreamKind.GEO else None,
        filters=serialize_filters(remote_stream),
    )
    local_stream.offers = []
    return local_stream


def build_stream_create_payload(
    campaign_id: int,
    stream: Stream,
) -> KeitaroStreamCreate:
    """Сформировать запрос создания потока по локальным данным."""
    filters = [
        KeitaroFilterRequest(**item)
        for item in (stream.filters or [])
        if item.get("mode") in {"accept", "reject"}
    ]
    return KeitaroStreamCreate(
        campaign_id=campaign_id,
        type=stream.keitaro_type,
        name=stream.name,
        stream_schema=stream.stream_schema,
        action_type=stream.action_type,
        action_payload=stream.action_payload,
        filters=filters,
        offers=build_offer_requests(stream),
    )


def build_offer_requests(stream: Stream) -> list[KeitaroOfferStreamRequest]:
    """Сформировать полный массив Offers для запроса Keitaro."""
    active_offers = [offer for offer in stream.offers if not offer.is_archived]
    weighted = [
        WeightedOffer(
            id=offer.id,
            weight=offer.weight,
            is_weight_locked=offer.is_weight_locked,
            is_archived=offer.is_archived,
        )
        for offer in stream.offers
    ]
    shares = to_keitaro_shares(weighted)
    return [
        KeitaroOfferStreamRequest(
            offer_id=offer.keitaro_offer_id,
            share=shares[offer.id],
            state="active",
        )
        for offer in active_offers
    ]


def apply_remote_offer(
    local_offer: StreamOffer,
    remote_offer: Any,
) -> None:
    """Применить состояние удалённого Offer к локальной записи."""
    local_offer.keitaro_offer_stream_id = remote_offer.id
    share = remote_offer.share
    archived = remote_offer.state == "disabled"
    if share is not None:
        weight = Decimal(share)
        if archived:
            local_offer.previous_weight = weight
            local_offer.weight = Decimal("0")
        else:
            local_offer.previous_weight = None
            local_offer.weight = weight
    elif archived:
        local_offer.previous_weight = local_offer.weight
        local_offer.weight = Decimal("0")
    if archived:
        if not local_offer.is_archived:
            local_offer.previous_is_weight_locked = local_offer.is_weight_locked
        local_offer.is_weight_locked = False
    else:
        local_offer.previous_is_weight_locked = None
    local_offer.is_archived = archived
    local_offer.sync_status = "removed" if archived else "synced"
    local_offer.synced_weight = local_offer.weight
    local_offer.synced_is_archived = archived
    local_offer.synced_is_weight_locked = local_offer.is_weight_locked


def mark_offer_removed(local_offer: StreamOffer) -> None:
    """Пометить Offer как удалённый в Keitaro, сохранив вес и Pin."""
    if not local_offer.is_archived:
        if local_offer.weight > Decimal("0"):
            local_offer.previous_weight = local_offer.weight
        local_offer.previous_is_weight_locked = local_offer.is_weight_locked
    local_offer.weight = Decimal("0")
    local_offer.is_archived = True
    local_offer.is_weight_locked = False
    local_offer.keitaro_offer_stream_id = None
    local_offer.sync_status = SyncStatus.REMOVED.value
    local_offer.synced_weight = Decimal("0")
    local_offer.synced_is_archived = True
    local_offer.synced_is_weight_locked = False
    local_offer.updated_at = datetime.now(UTC)


def create_local_offer_from_remote(
    stream_id: uuid.UUID,
    remote_offer: Any,
) -> StreamOffer:
    """Создать локальную запись Offer из ответа Keitaro."""
    now = datetime.now(UTC)
    archived = remote_offer.state == "disabled"
    share = Decimal(remote_offer.share) if remote_offer.share is not None else Decimal("0")
    return StreamOffer(
        id=uuid.uuid4(),
        stream_id=stream_id,
        keitaro_offer_id=remote_offer.offer_id,
        keitaro_offer_stream_id=remote_offer.id,
        name=None,
        weight=Decimal("0") if archived else share,
        is_weight_locked=False,
        is_archived=archived,
        sync_status="removed" if archived else "synced",
        synced_weight=Decimal("0") if archived else share,
        synced_is_archived=archived,
        synced_is_weight_locked=False,
        previous_weight=share if archived else None,
        created_at=now,
        updated_at=now,
    )


def apply_redistribution(stream: Stream) -> None:
    """Перераспределить веса Offers и отметить изменённые записи."""
    weighted = [
        WeightedOffer(
            id=offer.id,
            weight=offer.weight,
            is_weight_locked=offer.is_weight_locked,
            is_archived=offer.is_archived,
        )
        for offer in stream.offers
    ]
    new_weights = redistribute_weights(weighted)
    now = datetime.now(UTC)
    for offer in stream.offers:
        new_weight = Decimal("0") if offer.is_archived else new_weights.get(offer.id, offer.weight)
        if new_weight == offer.weight:
            continue
        offer.weight = new_weight
        offer.updated_at = now
        if offer.sync_status in {
            SyncStatus.SYNCED.value,
            SyncStatus.FAILED.value,
        }:
            offer.sync_status = SyncStatus.PENDING_UPDATE.value
    stream.updated_at = now


def _remote_has_country(remote_stream: KeitaroStream, geo_code: str) -> bool:
    """Проверить наличие GEO-кода в фильтре страны Keitaro."""
    return any(
        stream_filter.name == COUNTRY_FILTER
        and stream_filter.mode == "accept"
        and geo_code in {str(item).upper() for item in stream_filter.payload}
        for stream_filter in remote_stream.filters
    )
