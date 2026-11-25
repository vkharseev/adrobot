"""Тесты KeitaroClient с использованием mock HTTP-транспорта."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import pytest_asyncio
from pydantic import ValidationError

from app.clients.keitaro_client import KeitaroClient, create_keitaro_client
from app.clients.keitaro_client_local import KeitaroClientLocal
from app.clients.keitaro_errors import (
    KeitaroConfigurationError,
    KeitaroHTTPError,
    KeitaroResponseError,
    KeitaroTimeoutError,
    KeitaroTransportError,
)
from app.clients.keitaro_schemas import (
    KeitaroCampaignCreate,
    KeitaroFilterRequest,
    KeitaroOfferStreamRequest,
    KeitaroStreamCreate,
    KeitaroStreamUpdate,
)
from app.core.config import Settings

API_KEY = "secret-api-key-for-tests"
BASE_URL = "https://keitaro.test"
Handler = Callable[[httpx.Request], httpx.Response]


def campaign_payload(campaign_id: int = 101) -> dict[str, Any]:
    """Вернуть правдоподобный ответ кампании Keitaro."""
    return {
        "id": campaign_id,
        "name": "Test Campaign",
        "alias": "test-campaign",
        "state": "active",
        "domain_id": 3,
        "bypass_cache": True,
    }


def stream_payload(stream_id: int = 11) -> dict[str, Any]:
    """Вернуть правдоподобный ответ потока Keitaro."""
    return {
        "id": stream_id,
        "campaign_id": 5,
        "name": "Geo",
        "type": "regular",
        "state": "active",
        "schema": "redirect",
        "action_type": "http",
        "action_payload": "https://google.com",
        "filters": [{"id": 1, "name": "country", "mode": "accept", "payload": ["AU"]}],
        "offers": [],
    }


def stream_payload_with_int_oid(stream_id: int = 11) -> dict[str, Any]:
    """Вернуть поток с числовым oid фильтра, как отдаёт тестовый стенд."""
    payload = stream_payload(stream_id)
    payload["filters"][0]["oid"] = 56
    return payload


def offer_payload(offer_id: int = 10) -> dict[str, Any]:
    """Вернуть правдоподобный ответ Offer Keitaro."""
    return {
        "id": offer_id,
        "name": "Offer 10",
        "state": "active",
        "action_type": "http",
        "action_payload": "https://offer.example.com",
        "country": ["US"],
    }


@pytest_asyncio.fixture
async def client_factory() -> AsyncIterator[Callable[[Handler], KeitaroClient]]:
    """Создавать клиентов на MockTransport и закрывать их после теста."""
    clients: list[KeitaroClient] = []

    def factory(handler: Handler) -> KeitaroClient:
        client = KeitaroClient(
            base_url=BASE_URL,
            api_key=API_KEY,
            timeout=5.0,
            transport=httpx.MockTransport(handler),
        )
        clients.append(client)
        return client

    yield factory

    for client in clients:
        await client.aclose()


async def test_get_campaigns_sends_api_key_and_query_params(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Передавать Api-Key и query-параметры пагинации."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=[campaign_payload()])

    client = client_factory(handler)

    campaigns = await client.get_campaigns(offset=2, limit=5)

    assert [campaign.id for campaign in campaigns] == [101]
    request = captured[0]
    assert request.method == "GET"
    assert request.url.path == "/admin_api/v1/campaigns"
    assert request.url.params["offset"] == "2"
    assert request.url.params["limit"] == "5"
    assert request.headers["Api-Key"] == API_KEY


async def test_get_campaign_accepts_extra_response_fields(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Принимать недокументированные поля фактического ответа Keitaro."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=campaign_payload(7))

    client = client_factory(handler)

    campaign = await client.get_campaign(7)

    assert campaign.id == 7
    assert campaign.domain_id == 3
    assert campaign.model_extra == {"bypass_cache": True}
    assert captured[0].url.path == "/admin_api/v1/campaigns/7"


async def test_get_stream_uses_stream_path(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Получать поток по ID через GET /streams/{id}."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=stream_payload(11))

    client = client_factory(handler)

    stream = await client.get_stream(11)

    assert stream.id == 11
    assert captured[0].url.path == "/admin_api/v1/streams/11"


async def test_create_campaign_sends_only_explicit_fields(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Отправлять JSON с заданными полями и приводить group_id к строке."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=campaign_payload(202))

    client = client_factory(handler)

    created = await client.create_campaign(
        KeitaroCampaignCreate(
            alias="adrobot-202",
            name="New Campaign",
            domain_id=3,
            group_id=4,
            traffic_source_id=5,
        )
    )

    assert created.id == 202
    request = captured[0]
    assert request.method == "POST"
    assert request.url.path == "/admin_api/v1/campaigns"
    assert request.headers["Content-Type"] == "application/json"
    assert json.loads(request.content) == {
        "alias": "adrobot-202",
        "name": "New Campaign",
        "domain_id": 3,
        "group_id": "4",
        "traffic_source_id": 5,
    }


async def test_create_campaign_omits_unset_optional_fields(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Не отправлять незаданные необязательные поля."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=campaign_payload())

    client = client_factory(handler)

    await client.create_campaign(KeitaroCampaignCreate(alias="a", name="n"))

    assert json.loads(captured[0].content) == {"alias": "a", "name": "n"}


async def test_get_campaign_streams_parses_nested_filters_and_offers(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Разбирать вложенные filters и offers из ответа потоков."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json=[
                stream_payload(11),
                {
                    "id": 12,
                    "campaign_id": 5,
                    "name": "Offers",
                    "type": "regular",
                    "state": "active",
                    "schema": "landings",
                    "action_type": "http",
                    "action_payload": None,
                    "filters": [],
                    "offers": [
                        {
                            "id": 100,
                            "stream_id": 12,
                            "offer_id": 10,
                            "state": "active",
                            "share": 100,
                        }
                    ],
                },
            ],
        )

    client = client_factory(handler)

    streams = await client.get_campaign_streams(5)

    assert captured[0].url.path == "/admin_api/v1/campaigns/5/streams"
    assert streams[0].stream_schema == "redirect"
    assert streams[0].filters[0].payload == ["AU"]
    assert streams[1].stream_schema == "landings"
    assert streams[1].offers[0].offer_id == 10
    assert streams[1].offers[0].share == 100


async def test_get_campaign_streams_accepts_int_filter_oid(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Принимать числовой oid фильтра в списке потоков кампании."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[stream_payload_with_int_oid(11)])

    client = client_factory(handler)

    streams = await client.get_campaign_streams(5)

    assert streams[0].filters[0].oid == "56"


async def test_create_stream_serializes_schema_alias(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Передавать schema в JSON, но использовать stream_schema в коде."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=stream_payload())

    client = client_factory(handler)

    await client.create_stream(
        KeitaroStreamCreate(
            campaign_id=5,
            type="regular",
            name="Geo",
            stream_schema="redirect",
            action_type="http",
            action_payload="https://google.com",
            filters=[
                KeitaroFilterRequest(
                    name="country",
                    mode="accept",
                    payload=["AU"],
                )
            ],
        )
    )

    request = captured[0]
    assert request.method == "POST"
    assert request.url.path == "/admin_api/v1/streams"
    body = json.loads(request.content)
    assert body["schema"] == "redirect"
    assert body["filters"] == [{"name": "country", "mode": "accept", "payload": ["AU"]}]
    assert "offers" not in body
    assert "state" not in body


async def test_create_stream_accepts_int_filter_oid(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Принимать числовой oid фильтра в ответе на создание Geo Stream."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=stream_payload_with_int_oid(11))

    client = client_factory(handler)

    stream = await client.create_stream(
        KeitaroStreamCreate(
            campaign_id=5,
            type="regular",
            name="Geo",
            stream_schema="redirect",
            action_type="http",
            action_payload="https://google.com",
            filters=[
                KeitaroFilterRequest(
                    name="country",
                    mode="accept",
                    payload=["CL"],
                )
            ],
        )
    )

    assert stream.filters[0].oid == "56"


async def test_update_stream_sends_only_explicit_fields(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Отправлять при PUT только явно переданные поля."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=stream_payload(12))

    client = client_factory(handler)

    await client.update_stream(
        12,
        KeitaroStreamUpdate(
            offers=[KeitaroOfferStreamRequest(offer_id=10, share=50, state="active")]
        ),
    )

    request = captured[0]
    assert request.method == "PUT"
    assert request.url.path == "/admin_api/v1/streams/12"
    assert json.loads(request.content) == {
        "offers": [{"offer_id": 10, "share": 50, "state": "active"}]
    }


async def test_delete_and_restore_stream_use_expected_methods(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Архивировать DELETE и восстанавливать POST без тела запроса."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=stream_payload(9))

    client = client_factory(handler)

    await client.delete_stream(9)
    await client.restore_stream(9)

    assert captured[0].method == "DELETE"
    assert captured[0].url.path == "/admin_api/v1/streams/9"
    assert captured[1].method == "POST"
    assert captured[1].url.path == "/admin_api/v1/streams/9/restore"
    assert captured[1].content == b""


async def test_stream_reference_methods(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Получать и разбирать справочники потоков."""
    responses: dict[str, Any] = {
        "/admin_api/v1/stream_types": [{"value": "regular", "name": "Regular"}],
        "/admin_api/v1/stream_schemas": [
            {
                "value": "redirect",
                "name": "Direct URL",
                "description": "streams.schemas.redirect_desc",
            }
        ],
        "/admin_api/v1/stream_filters": [
            {
                "value": "country",
                "tooltip": "Country",
                "modes": {"accept": "IS", "reject": "IS NOT"},
                "group": "filters.groups.geo",
                "defaults": "",
            }
        ],
        "/admin_api/v1/streams_actions": [
            {
                "key": "http",
                "name": "HttpRedirect",
                "field": "url",
                "type": "redirect",
                "description": "Recommended.",
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=responses[request.url.path])

    client = client_factory(handler)

    types = await client.get_stream_types()
    schemas = await client.get_stream_schemas()
    filters = await client.get_stream_filters()
    actions = await client.get_streams_actions()

    assert types[0].value == "regular"
    assert schemas[0].description == "streams.schemas.redirect_desc"
    assert filters[0].modes["accept"] == "IS"
    assert filters[0].group == "filters.groups.geo"
    assert actions[0].key == "http"


async def test_offer_methods(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Получать глобальный список Offers и Offer по ID."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if request.url.path == "/admin_api/v1/offers":
            return httpx.Response(200, json=[offer_payload()])
        return httpx.Response(200, json=offer_payload(11))

    client = client_factory(handler)

    offers = await client.get_offers()
    offer = await client.get_offer(11)

    assert offers[0].id == 10
    assert offers[0].name == "Offer 10"
    assert offers[0].country == ["US"]
    assert offer.id == 11
    assert offer.name == "Offer 10"
    assert captured[0].url.path == "/admin_api/v1/offers"
    assert captured[1].url.path == "/admin_api/v1/offers/11"


async def test_campaign_reference_methods(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Получать домены, группы и источники трафика для Campaign Creator."""
    captured: list[httpx.Request] = []
    responses: dict[str, Any] = {
        "/admin_api/v1/domains": [{"id": 1, "name": "example.com"}],
        "/admin_api/v1/groups": [{"id": 2, "name": "Campaigns", "type": "campaigns"}],
        "/admin_api/v1/traffic_sources": [{"id": 3, "name": "Source"}],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=responses[request.url.path])

    client = client_factory(handler)

    domains = await client.get_domains()
    groups = await client.get_groups("offers")
    sources = await client.get_traffic_sources()

    assert domains[0].name == "example.com"
    assert groups[0].type == "campaigns"
    assert sources[0].name == "Source"
    assert captured[1].url.params["type"] == "offers"


@pytest.mark.parametrize(
    ("status_code", "body", "expected_fragment"),
    [
        (401, {"error": "Access denied"}, "Access denied"),
        (404, {"error": "Entity not found"}, "Entity not found"),
        (406, {"name": ["Name is required"]}, "name"),
        (500, {"error": "Internal error"}, "Internal error"),
    ],
)
async def test_http_errors(
    client_factory: Callable[[Handler], KeitaroClient],
    status_code: int,
    body: dict[str, Any],
    expected_fragment: str,
) -> None:
    """Преобразовывать HTTP-ошибки в KeitaroHTTPError с диагностикой."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=body)

    client = client_factory(handler)

    with pytest.raises(KeitaroHTTPError) as exc_info:
        await client.get_campaign(1)

    error = exc_info.value
    assert error.status_code == status_code
    assert error.unknown_outcome is False
    assert expected_fragment in str(error)
    assert API_KEY not in str(error)


async def test_connection_error_on_write_marks_outcome_unknown(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Считать результат изменяющего запроса неопределённым при обрыве связи."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = client_factory(handler)

    with pytest.raises(KeitaroTransportError) as exc_info:
        await client.create_campaign(KeitaroCampaignCreate(alias="a", name="n"))

    error = exc_info.value
    assert error.unknown_outcome is True
    assert error.method == "POST"
    assert error.path == "/campaigns"
    assert API_KEY not in str(error)


async def test_connection_error_on_read_has_known_outcome(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Не помечать GET-запрос неопределённым результатом."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = client_factory(handler)

    with pytest.raises(KeitaroTransportError) as exc_info:
        await client.get_campaign(1)

    assert exc_info.value.unknown_outcome is False


async def test_timeout_is_reported_separately(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Различать таймаут и прочие сетевые ошибки."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    client = client_factory(handler)

    with pytest.raises(KeitaroTimeoutError) as exc_info:
        await client.create_stream(
            KeitaroStreamCreate(
                campaign_id=1,
                type="regular",
                name="Geo",
                stream_schema="redirect",
                action_type="http",
            )
        )

    assert exc_info.value.unknown_outcome is True
    assert isinstance(exc_info.value, KeitaroTransportError)


async def test_invalid_json_on_read_is_response_error(
    client_factory: Callable[[Handler], KeitaroClient],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Сообщать о некорректном JSON без неопределённого результата для GET."""
    caplog.set_level(logging.ERROR, logger="app.clients.keitaro_client")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"not-json",
            headers={"Content-Type": "application/json"},
        )

    client = client_factory(handler)

    with pytest.raises(KeitaroResponseError) as exc_info:
        await client.get_campaign(1)

    assert exc_info.value.unknown_outcome is False
    assert "Некорректный JSON" in caplog.text
    assert API_KEY not in caplog.text


async def test_invalid_json_on_write_marks_outcome_unknown(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Считать результат изменяющего запроса неопределённым при плохом JSON."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"not-json",
            headers={"Content-Type": "application/json"},
        )

    client = client_factory(handler)

    with pytest.raises(KeitaroResponseError) as exc_info:
        await client.create_campaign(KeitaroCampaignCreate(alias="a", name="n"))

    assert exc_info.value.unknown_outcome is True


async def test_http_error_on_write_is_confirmed_failure(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Считать HTTP-ошибку изменяющего запроса подтверждённым отказом."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "Bad request"})

    client = client_factory(handler)

    with pytest.raises(KeitaroHTTPError) as exc_info:
        await client.create_campaign(KeitaroCampaignCreate(alias="a", name="n"))

    assert exc_info.value.unknown_outcome is False
    assert exc_info.value.status_code == 400


async def test_transport_error_is_not_retried(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Не выполнять автоматический повтор изменяющего запроса."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ConnectError("connection refused", request=request)

    client = client_factory(handler)

    with pytest.raises(KeitaroTransportError):
        await client.create_campaign(KeitaroCampaignCreate(alias="a", name="n"))

    assert len(calls) == 1


async def test_schema_mismatch_is_response_error(
    client_factory: Callable[[Handler], KeitaroClient],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Сообщать о несоответствии ответа Pydantic-схеме."""
    caplog.set_level(logging.ERROR, logger="app.clients.keitaro_client")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"name": "Campaign without id"})

    client = client_factory(handler)

    with pytest.raises(KeitaroResponseError) as exc_info:
        await client.get_campaign(1)

    assert "не соответствующий схеме" in str(exc_info.value)
    assert "не соответствует схеме" in caplog.text
    assert API_KEY not in str(exc_info.value)
    assert API_KEY not in caplog.text


async def test_logs_requests_without_api_key(
    client_factory: Callable[[Handler], KeitaroClient],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Логировать метод, путь, статус и длительность без API Key."""
    caplog.set_level(logging.INFO, logger="app.clients.keitaro_client")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=campaign_payload())

    client = client_factory(handler)

    await client.get_campaign(1)

    assert "GET" in caplog.text
    assert "/campaigns/1" in caplog.text
    assert "200" in caplog.text
    assert API_KEY not in caplog.text


async def test_api_key_is_not_logged_at_debug_level(
    client_factory: Callable[[Handler], KeitaroClient],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Не выводить API Key даже при включённом DEBUG-логировании."""
    caplog.set_level(logging.DEBUG)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=campaign_payload())

    client = client_factory(handler)

    await client.get_campaign(1)

    assert API_KEY not in caplog.text


async def test_error_logs_do_not_contain_api_key(
    client_factory: Callable[[Handler], KeitaroClient],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Не выводить API Key в логах ошибок."""
    caplog.set_level(logging.WARNING, logger="app.clients.keitaro_client")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "Access denied"})

    client = client_factory(handler)

    with pytest.raises(KeitaroHTTPError):
        await client.get_campaign(1)

    assert "Access denied" in caplog.text
    assert API_KEY not in caplog.text


async def test_client_can_be_closed(
    client_factory: Callable[[Handler], KeitaroClient],
) -> None:
    """Закрывать HTTP-клиент и запрещать запросы после закрытия."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[])

    client = client_factory(handler)

    assert client.is_closed is False
    await client.aclose()
    assert client.is_closed is True

    with pytest.raises(RuntimeError):
        await client.get_campaigns()


def test_create_client_returns_none_without_configuration() -> None:
    """Не создавать клиент, если Keitaro не настроен."""
    settings = Settings(
        keitaro_client="keitaro_client",
        keitaro_base_url=None,
        keitaro_api_key=None,
    )

    assert create_keitaro_client(settings) is None


def test_create_client_requires_both_settings() -> None:
    """Требовать и URL, и API Key при неполной конфигурации."""
    with pytest.raises(KeitaroConfigurationError):
        create_keitaro_client(
            Settings(
                keitaro_client="keitaro_client",
                keitaro_base_url="https://keitaro.test",
                keitaro_api_key=None,
            )
        )

    with pytest.raises(KeitaroConfigurationError):
        create_keitaro_client(
            Settings(
                keitaro_client="keitaro_client",
                keitaro_base_url=None,
                keitaro_api_key="key",
            )
        )


async def test_create_client_from_settings() -> None:
    """Создавать клиент из валидной конфигурации приложения."""
    settings = Settings(
        keitaro_client="keitaro_client",
        keitaro_base_url="https://keitaro.test",
        keitaro_api_key="key",
        keitaro_timeout=7.0,
    )

    client = create_keitaro_client(settings)

    assert client is not None
    assert isinstance(client, KeitaroClient)
    assert client.base_url == "https://keitaro.test/admin_api/v1/"
    assert client.timeout == 7.0
    await client.aclose()


async def test_create_local_client_from_settings() -> None:
    """Создавать локальный клиент без URL и API Key."""
    settings = Settings(
        keitaro_client="keitaro_client_local",
        keitaro_base_url=None,
        keitaro_api_key=None,
    )

    client = create_keitaro_client(settings)

    assert isinstance(client, KeitaroClientLocal)
    await client.aclose()


def test_reject_unknown_client_mode() -> None:
    """Отклонять неизвестное значение KEITARO_CLIENT."""
    with pytest.raises(ValidationError):
        Settings(keitaro_client="unknown")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("https://keitaro.test", "https://keitaro.test/admin_api/v1/"),
        ("https://keitaro.test/", "https://keitaro.test/admin_api/v1/"),
        (
            "https://keitaro.test/admin_api/v1",
            "https://keitaro.test/admin_api/v1/",
        ),
        (
            "https://keitaro.test/admin_api/v1/",
            "https://keitaro.test/admin_api/v1/",
        ),
    ],
)
async def test_base_url_normalization(base_url: str, expected: str) -> None:
    """Добавлять /admin_api/v1 только при его отсутствии."""
    client = KeitaroClient(base_url=base_url, api_key=API_KEY)

    assert client.base_url == expected
    await client.aclose()


@pytest.mark.parametrize(
    "base_url",
    ["", "ftp://keitaro.test", "not-a-url", "https://keitaro.test?x=1"],
)
def test_invalid_base_url_is_configuration_error(base_url: str) -> None:
    """Отклонять некорректный базовый URL."""
    with pytest.raises(KeitaroConfigurationError):
        KeitaroClient(base_url=base_url, api_key=API_KEY)


def test_timeout_must_be_positive() -> None:
    """Отклонять неположительный таймаут."""
    with pytest.raises(KeitaroConfigurationError):
        KeitaroClient(base_url=BASE_URL, api_key=API_KEY, timeout=0)


def test_api_key_is_required() -> None:
    """Отклонять пустой API Key."""
    with pytest.raises(KeitaroConfigurationError):
        KeitaroClient(base_url=BASE_URL, api_key="   ")
