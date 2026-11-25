"""Тесты локального in-memory клиента Keitaro."""

from __future__ import annotations

import pytest

from app.clients.keitaro_client_local import KeitaroClientLocal
from app.clients.keitaro_errors import KeitaroHTTPError
from app.clients.keitaro_schemas import (
    KeitaroCampaignCreate,
    KeitaroFilterRequest,
    KeitaroOfferStreamRequest,
    KeitaroStreamCreate,
    KeitaroStreamUpdate,
)


def campaign_payload(
    *,
    alias: str = "local-campaign",
    name: str = "Local Campaign",
) -> KeitaroCampaignCreate:
    """Вернуть запрос создания кампании."""
    return KeitaroCampaignCreate(
        alias=alias,
        name=name,
        domain_id=1,
        group_id="2",
        traffic_source_id=3,
    )


def stream_payload(
    campaign_id: int,
    *,
    name: str = "Offers",
    stream_schema: str = "landings",
    offers: list[KeitaroOfferStreamRequest] | None = None,
    filters: list[KeitaroFilterRequest] | None = None,
) -> KeitaroStreamCreate:
    """Вернуть запрос создания потока."""
    return KeitaroStreamCreate(
        campaign_id=campaign_id,
        type="regular",
        name=name,
        stream_schema=stream_schema,
        action_type="http",
        action_payload=None if stream_schema == "landings" else "https://google.com",
        filters=filters or [],
        offers=offers or [],
    )


async def test_local_client_campaign_lifecycle() -> None:
    """Создавать кампании, читать их и поддерживать пагинацию."""
    client = KeitaroClientLocal()

    first = await client.create_campaign(campaign_payload(alias="first", name="First"))
    second = await client.create_campaign(campaign_payload(alias="second", name="Second"))

    assert first.id != second.id
    assert first.alias == "first"
    assert first.group_id == 2

    stored = await client.get_campaign(first.id)
    assert stored.name == "First"

    campaigns = await client.get_campaigns()
    assert [campaign.id for campaign in campaigns] == [first.id, second.id]

    page = await client.get_campaigns(offset=1, limit=1)
    assert [campaign.id for campaign in page] == [second.id]

    with pytest.raises(KeitaroHTTPError) as error:
        await client.get_campaign(999999)
    assert error.value.status_code == 404

    await client.aclose()


async def test_local_client_stream_and_offer_lifecycle() -> None:
    """Создавать потоки и обновлять состав Offers с сохранением ID связей."""
    client = KeitaroClientLocal()
    campaign = await client.create_campaign(campaign_payload())

    geo = await client.create_stream(
        stream_payload(
            campaign.id,
            name="Geo",
            stream_schema="redirect",
            filters=[KeitaroFilterRequest(name="country", mode="accept", payload=["AU"])],
        )
    )
    offers_stream = await client.create_stream(
        stream_payload(
            campaign.id,
            offers=[KeitaroOfferStreamRequest(offer_id=101, share=100)],
        )
    )

    assert geo.position == 1
    assert geo.stream_schema == "redirect"
    assert geo.filters[0].payload == ["AU"]
    assert offers_stream.position == 2
    assert offers_stream.offers[0].share == 100

    streams = await client.get_campaign_streams(campaign.id)
    assert [stream.id for stream in streams] == [geo.id, offers_stream.id]

    first_link_id = offers_stream.offers[0].id
    assert first_link_id is not None

    updated = await client.update_stream(
        offers_stream.id,
        KeitaroStreamUpdate(
            offers=[
                KeitaroOfferStreamRequest(offer_id=101, share=50),
                KeitaroOfferStreamRequest(offer_id=102, share=50),
            ]
        ),
    )

    links = {offer.offer_id: offer for offer in updated.offers}
    assert links[101].id == first_link_id
    assert links[102].id is not None
    assert links[101].share == 50
    assert links[102].share == 50

    second_link_id = links[102].id
    updated = await client.update_stream(
        offers_stream.id,
        KeitaroStreamUpdate(offers=[KeitaroOfferStreamRequest(offer_id=102, share=100)]),
    )

    assert [offer.offer_id for offer in updated.offers] == [102]
    assert updated.offers[0].id == second_link_id

    stored = await client.get_stream(offers_stream.id)
    assert [offer.offer_id for offer in stored.offers] == [102]

    await client.aclose()


async def test_local_client_update_preserves_unset_fields() -> None:
    """Не менять поля, которые не переданы в запросе обновления."""
    client = KeitaroClientLocal()
    campaign = await client.create_campaign(campaign_payload())
    stream = await client.create_stream(
        stream_payload(
            campaign.id,
            filters=[KeitaroFilterRequest(name="country", mode="accept", payload=["AU"])],
            offers=[KeitaroOfferStreamRequest(offer_id=101, share=100)],
        )
    )

    updated = await client.update_stream(
        stream.id,
        KeitaroStreamUpdate(name="Renamed"),
    )

    assert updated.name == "Renamed"
    assert updated.filters[0].payload == ["AU"]
    assert [offer.offer_id for offer in updated.offers] == [101]

    await client.aclose()


async def test_local_client_rejects_unknown_offer() -> None:
    """Не изменять поток при ссылке на отсутствующий Offer."""
    client = KeitaroClientLocal()
    campaign = await client.create_campaign(campaign_payload())
    stream = await client.create_stream(
        stream_payload(
            campaign.id,
            offers=[KeitaroOfferStreamRequest(offer_id=101, share=100)],
        )
    )

    with pytest.raises(KeitaroHTTPError) as error:
        await client.update_stream(
            stream.id,
            KeitaroStreamUpdate(offers=[KeitaroOfferStreamRequest(offer_id=999999, share=100)]),
        )

    assert error.value.status_code == 404
    stored = await client.get_stream(stream.id)
    assert [offer.offer_id for offer in stored.offers] == [101]

    await client.aclose()


async def test_local_client_offers_and_dictionaries() -> None:
    """Возвращать предзаполненные Offers и справочники."""
    client = KeitaroClientLocal()

    offers = await client.get_offers()
    assert len(offers) == 10
    assert [offer.id for offer in offers] == sorted(offer.id for offer in offers)

    offer = await client.get_offer(101)
    assert offer.name.startswith("Miaflow")

    with pytest.raises(KeitaroHTTPError) as error:
        await client.get_offer(999999)
    assert error.value.status_code == 404

    assert {item.value for item in await client.get_stream_types()} == {
        "regular",
        "default",
        "forced",
    }
    assert {item.value for item in await client.get_stream_schemas()} == {
        "landings",
        "redirect",
        "action",
    }
    assert any(item.value == "country" for item in await client.get_stream_filters())
    assert any(item.key == "http" for item in await client.get_streams_actions())
    assert await client.get_domains()
    assert await client.get_groups()
    assert await client.get_traffic_sources()

    await client.aclose()


async def test_local_client_returns_copies() -> None:
    """Не позволять изменять внутреннее состояние через ответы."""
    client = KeitaroClientLocal()
    campaign = await client.create_campaign(campaign_payload())
    stream = await client.create_stream(
        stream_payload(
            campaign.id,
            offers=[KeitaroOfferStreamRequest(offer_id=101, share=100)],
        )
    )

    offer = await client.get_offer(101)
    offer.name = "changed"
    assert (await client.get_offer(101)).name != "changed"

    campaign.name = "changed"
    assert (await client.get_campaign(campaign.id)).name == "Local Campaign"

    stream.offers.clear()
    assert len((await client.get_stream(stream.id)).offers) == 1

    await client.aclose()


async def test_local_client_stream_not_found() -> None:
    """Возвращать 404 для отсутствующего потока и кампании."""
    client = KeitaroClientLocal()

    with pytest.raises(KeitaroHTTPError):
        await client.get_stream(999999)
    with pytest.raises(KeitaroHTTPError):
        await client.create_stream(stream_payload(999999))

    await client.aclose()


async def test_local_client_delete_and_restore_stream() -> None:
    """Менять состояние потока при архивации и восстановлении."""
    client = KeitaroClientLocal()
    campaign = await client.create_campaign(campaign_payload())
    stream = await client.create_stream(stream_payload(campaign.id))

    deleted = await client.delete_stream(stream.id)
    assert deleted.state == "deleted"

    restored = await client.restore_stream(stream.id)
    assert restored.state == "active"

    await client.aclose()


async def test_local_client_demo_fetch_for_any_campaign() -> None:
    """Добавлять Offers 107–109 при Fetch для любой кампании."""
    client = KeitaroClientLocal(demo_fetch=True)
    campaign_id = 777

    streams = await client.get_campaign_streams(campaign_id, demo_fetch=True)

    assert len(streams) == 1
    offer_stream = streams[0]
    assert offer_stream.campaign_id == campaign_id
    assert offer_stream.stream_schema == "landings"
    assert [offer.offer_id for offer in offer_stream.offers] == [107, 108, 109]
    assert sum(offer.share or 0 for offer in offer_stream.offers) == 100
    assert (await client.get_campaign(campaign_id)).id == campaign_id

    repeated = await client.get_campaign_streams(campaign_id, demo_fetch=True)
    assert [stream.id for stream in repeated] == [offer_stream.id]
    assert [offer.offer_id for offer in repeated[0].offers] == [107, 108, 109]
    assert [offer.id for offer in repeated[0].offers] == [offer.id for offer in offer_stream.offers]

    await client.aclose()


async def test_local_client_demo_fetch_replaces_first_offer_stream() -> None:
    """Обновлять первый Offer-поток существующей кампании."""
    client = KeitaroClientLocal(demo_fetch=True)
    campaign = await client.create_campaign(campaign_payload())
    geo = await client.create_stream(
        stream_payload(
            campaign.id,
            name="Geo",
            stream_schema="redirect",
            filters=[
                KeitaroFilterRequest(
                    name="country",
                    mode="accept",
                    payload=["AU"],
                )
            ],
        )
    )
    offers_stream = await client.create_stream(
        stream_payload(
            campaign.id,
            name="Offers",
            offers=[KeitaroOfferStreamRequest(offer_id=101, share=100)],
        )
    )

    streams = await client.get_campaign_streams(campaign.id, demo_fetch=True)

    assert {stream.id for stream in streams} == {geo.id, offers_stream.id}
    updated_offers = next(stream for stream in streams if stream.id == offers_stream.id)
    assert [offer.offer_id for offer in updated_offers.offers] == [107, 108, 109]
    assert sum(offer.share or 0 for offer in updated_offers.offers) == 100
    geo_after = next(stream for stream in streams if stream.id == geo.id)
    assert geo_after.filters[0].payload == ["AU"]

    await client.aclose()
