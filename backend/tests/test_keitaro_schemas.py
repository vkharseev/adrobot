"""Тесты Pydantic-моделей Keitaro API."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.clients.keitaro_schemas import (
    KeitaroCampaign,
    KeitaroCampaignCreate,
    KeitaroFilter,
    KeitaroOfferStreamRequest,
    KeitaroStream,
    KeitaroStreamCreate,
    KeitaroStreamUpdate,
)


def test_campaign_response_accepts_extra_fields() -> None:
    """Сохранять недокументированные поля ответа кампании."""
    campaign = KeitaroCampaign.model_validate(
        {
            "id": 1,
            "name": "Campaign",
            "domain_id": 2,
            "bypass_cache": True,
        }
    )

    assert campaign.domain_id == 2
    assert campaign.model_extra == {"bypass_cache": True}


def test_filter_payload_normalizes_string_none_and_list() -> None:
    """Приводить payload фильтра к списку строк."""
    assert KeitaroFilter.model_validate({"name": "country", "payload": "AU"}).payload == ["AU"]
    assert KeitaroFilter.model_validate({"name": "country"}).payload == []
    assert KeitaroFilter.model_validate({"name": "country", "payload": None}).payload == []
    assert KeitaroFilter.model_validate({"name": "country", "payload": ["AU", "US"]}).payload == [
        "AU",
        "US",
    ]


def test_filter_oid_normalizes_int_to_string() -> None:
    """Приводить числовой oid фильтра к строке, как в спецификации."""
    assert KeitaroFilter.model_validate({"name": "country", "oid": 56}).oid == "56"
    assert KeitaroFilter.model_validate({"name": "country", "oid": "56"}).oid == "56"
    assert KeitaroFilter.model_validate({"name": "country"}).oid is None


def test_stream_response_reads_schema_alias_and_extras() -> None:
    """Читать поле schema через alias и сохранять лишние поля."""
    stream = KeitaroStream.model_validate(
        {
            "id": 1,
            "name": "Geo",
            "schema": "redirect",
            "unknown_field": 1,
        }
    )

    assert stream.stream_schema == "redirect"
    assert stream.model_extra == {"unknown_field": 1}


def test_stream_create_serializes_schema_alias() -> None:
    """Сериализовать stream_schema в поле schema и не слать лишнее."""
    payload = KeitaroStreamCreate(
        campaign_id=1,
        type="regular",
        name="Geo",
        stream_schema="redirect",
        action_type="http",
    )

    dumped = payload.model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped["schema"] == "redirect"
    assert "stream_schema" not in dumped
    assert "filters" not in dumped
    assert "offers" not in dumped


def test_stream_create_rejects_unknown_fields() -> None:
    """Запрещать неизвестные поля в запросе к Keitaro."""
    with pytest.raises(ValidationError):
        KeitaroStreamCreate(
            campaign_id=1,
            type="regular",
            name="Geo",
            stream_schema="redirect",
            action_type="http",
            unknown_field=True,
        )


def test_campaign_create_normalizes_group_id_and_excludes_unset() -> None:
    """Приводить group_id к строке и исключать незаданные поля."""
    payload = KeitaroCampaignCreate(alias="a", name="n", group_id=42)

    dumped = payload.model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == {"alias": "a", "name": "n", "group_id": "42"}


def test_offer_stream_request_requires_offer_id_and_share() -> None:
    """Требовать offer_id и share в связи Offer с потоком."""
    with pytest.raises(ValidationError):
        KeitaroOfferStreamRequest(offer_id=1)
    with pytest.raises(ValidationError):
        KeitaroOfferStreamRequest(share=100)


def test_stream_update_allows_partial_payload() -> None:
    """Позволять частичное обновление потока."""
    update = KeitaroStreamUpdate(offers=[KeitaroOfferStreamRequest(offer_id=1, share=100)])

    dumped = update.model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == {"offers": [{"offer_id": 1, "share": 100}]}


def test_stream_state_literal_validation() -> None:
    """Отклонять неподтверждённое состояние потока."""
    with pytest.raises(ValidationError):
        KeitaroStreamUpdate(state="unknown")  # type: ignore[arg-type]
