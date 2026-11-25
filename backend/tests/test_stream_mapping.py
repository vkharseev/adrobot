"""Тесты сопоставления локальных и удалённых потоков."""

from __future__ import annotations

from types import SimpleNamespace

from app.clients.keitaro_schemas import KeitaroFilter, KeitaroStream
from app.services.stream_mapping import match_remote_streams


def _geo_stream(stream_id: int) -> KeitaroStream:
    """Вернуть удалённый Geo Stream."""
    return KeitaroStream(
        id=stream_id,
        name="Geo",
        stream_schema="redirect",
        action_type="http",
        action_payload="https://google.com",
        filters=[
            KeitaroFilter(
                name="country",
                mode="accept",
                payload=["RU"],
            )
        ],
    )


def _offer_stream(stream_id: int) -> KeitaroStream:
    """Вернуть удалённый Offer Stream."""
    return KeitaroStream(
        id=stream_id,
        name="Offers",
        stream_schema="landings",
        action_type="http",
        offers=[],
    )


def test_exact_id_ignored_when_remote_kind_differs() -> None:
    """Не сопоставлять Geo Stream с Offer Stream при совпадении ID."""
    local_geo = SimpleNamespace(
        keitaro_stream_id=5001,
        kind="geo",
        geo_code="RU",
    )

    matches = match_remote_streams(
        local_geo,
        [_offer_stream(5001), _geo_stream(5002)],
    )

    assert [stream.id for stream in matches] == [5002]


def test_exact_id_used_for_matching_kind() -> None:
    """Сопоставлять поток по ID, если тип совпадает."""
    local_offer = SimpleNamespace(
        keitaro_stream_id=5001,
        kind="offer",
        geo_code=None,
    )

    matches = match_remote_streams(
        local_offer,
        [_offer_stream(5001), _geo_stream(5002)],
    )

    assert [stream.id for stream in matches] == [5001]
