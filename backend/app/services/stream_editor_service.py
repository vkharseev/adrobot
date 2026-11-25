"""Локальные операции Campaign Editor."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.campaign import Campaign
from app.models.enums import PublishStatus, StreamKind, SyncStatus
from app.models.stream import Stream, StreamOffer
from app.services.campaign_errors import (
    CampaignNotFoundError,
    CampaignStateConflictError,
)
from app.services.stream_errors import (
    DuplicateStreamOfferError,
    EditorStateConflictError,
    StreamError,
    StreamStorageError,
)
from app.services.stream_mapping import apply_redistribution
from app.services.stream_queries import require_offer, require_stream, select_campaign

logger = logging.getLogger(__name__)

ZERO = Decimal("0")


class StreamEditorService:
    """Выполнять локальные операции над потоками и Offers."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_campaign(self, campaign_id: uuid.UUID) -> Campaign:
        """Получить кампанию с потоками и Offers."""
        return await self._load_campaign(campaign_id)

    async def get_stream(
        self,
        campaign_id: uuid.UUID,
        stream_id: uuid.UUID,
    ) -> Stream:
        """Получить поток кампании с Offers."""
        campaign = await self._load_campaign(campaign_id)
        return require_stream(campaign, stream_id)

    async def list_offers(
        self,
        campaign_id: uuid.UUID,
        stream_id: uuid.UUID,
    ) -> Stream:
        """Получить Offers потока."""
        return await self.get_stream(campaign_id, stream_id)

    async def add_offer(
        self,
        campaign_id: uuid.UUID,
        stream_id: uuid.UUID,
        keitaro_offer_id: int,
        name: str | None = None,
    ) -> Campaign:
        """Локально добавить Offer в Offer Stream."""
        try:
            async with self._session.begin():
                campaign = await select_campaign(self._session, campaign_id, for_update=True)
                self._ensure_published(campaign)
                stream = require_stream(campaign, stream_id)
                self._require_offer_stream(stream)
                self._ensure_no_unknown_offers(stream)
                if any(offer.keitaro_offer_id == keitaro_offer_id for offer in stream.offers):
                    raise DuplicateStreamOfferError(keitaro_offer_id)

                now = datetime.now(UTC)
                offer = StreamOffer(
                    id=uuid.uuid4(),
                    stream_id=stream.id,
                    keitaro_offer_id=keitaro_offer_id,
                    keitaro_offer_stream_id=None,
                    name=name,
                    weight=ZERO,
                    is_weight_locked=False,
                    is_archived=False,
                    sync_status=SyncStatus.PENDING_CREATE.value,
                    created_at=now,
                    updated_at=now,
                )
                stream.offers.append(offer)
                self._redistribute(stream)
                campaign.updated_at = now
        except StreamError, CampaignNotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.exception(
                "Не удалось добавить Offer %s в поток %s",
                keitaro_offer_id,
                stream_id,
            )
            raise StreamStorageError("Не удалось сохранить Offer") from exc

        logger.info(
            "Offer %s добавлен локально в поток %s кампании %s",
            keitaro_offer_id,
            stream_id,
            campaign_id,
        )
        return await self._load_campaign(campaign_id)

    async def remove_offer(
        self,
        campaign_id: uuid.UUID,
        stream_id: uuid.UUID,
        offer_link_id: uuid.UUID,
    ) -> Campaign:
        """Локально удалить Offer из потока."""
        try:
            async with self._session.begin():
                campaign = await select_campaign(self._session, campaign_id, for_update=True)
                self._ensure_published(campaign)
                stream = require_stream(campaign, stream_id)
                offer = require_offer(stream, offer_link_id)
                self._ensure_no_unknown_offers(stream)

                if not offer.is_archived:
                    now = datetime.now(UTC)
                    if (
                        offer.sync_status == SyncStatus.PENDING_CREATE.value
                        and offer.keitaro_offer_stream_id is None
                    ):
                        stream.offers.remove(offer)
                    else:
                        offer.previous_weight = offer.weight
                        offer.previous_is_weight_locked = offer.is_weight_locked
                        offer.weight = ZERO
                        offer.is_archived = True
                        offer.is_weight_locked = False
                        offer.sync_status = SyncStatus.PENDING_DELETE.value
                        offer.updated_at = now
                    self._redistribute(stream)
                    campaign.updated_at = now
        except StreamError, CampaignNotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.exception(
                "Не удалось удалить Offer %s из потока %s",
                offer_link_id,
                stream_id,
            )
            raise StreamStorageError("Не удалось удалить Offer") from exc

        logger.info(
            "Offer %s удалён локально из потока %s кампании %s",
            offer_link_id,
            stream_id,
            campaign_id,
        )
        return await self._load_campaign(campaign_id)

    async def restore_offer(
        self,
        campaign_id: uuid.UUID,
        stream_id: uuid.UUID,
        offer_link_id: uuid.UUID,
    ) -> Campaign:
        """Вернуть удалённый Offer в активный список."""
        try:
            async with self._session.begin():
                campaign = await select_campaign(self._session, campaign_id, for_update=True)
                self._ensure_published(campaign)
                stream = require_stream(campaign, stream_id)
                offer = require_offer(stream, offer_link_id)
                self._ensure_no_unknown_offers(stream)

                if offer.is_archived:
                    now = datetime.now(UTC)
                    offer.is_archived = False
                    offer.is_weight_locked = bool(offer.previous_is_weight_locked)
                    offer.weight = (
                        offer.previous_weight if offer.previous_weight is not None else ZERO
                    )
                    offer.previous_weight = None
                    offer.previous_is_weight_locked = None
                    offer.sync_status = (
                        SyncStatus.PENDING_CREATE.value
                        if offer.keitaro_offer_stream_id is None
                        else SyncStatus.PENDING_UPDATE.value
                    )
                    offer.updated_at = now
                    self._redistribute(stream)
                    campaign.updated_at = now
        except StreamError, CampaignNotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.exception(
                "Не удалось восстановить Offer %s потока %s",
                offer_link_id,
                stream_id,
            )
            raise StreamStorageError("Не удалось восстановить Offer") from exc

        logger.info(
            "Offer %s восстановлен локально в потоке %s кампании %s",
            offer_link_id,
            stream_id,
            campaign_id,
        )
        return await self._load_campaign(campaign_id)

    async def set_pin(
        self,
        campaign_id: uuid.UUID,
        stream_id: uuid.UUID,
        offer_link_id: uuid.UUID,
        *,
        locked: bool,
    ) -> Campaign:
        """Зафиксировать или снять фиксацию веса Offer."""
        try:
            async with self._session.begin():
                campaign = await select_campaign(self._session, campaign_id, for_update=True)
                self._ensure_published(campaign)
                stream = require_stream(campaign, stream_id)
                offer = require_offer(stream, offer_link_id)
                self._ensure_no_unknown_offers(stream)

                if offer.is_archived:
                    raise EditorStateConflictError("Нельзя зафиксировать вес удалённого Offer")

                now = datetime.now(UTC)
                offer.is_weight_locked = locked
                offer.updated_at = now
                self._redistribute(stream)
                campaign.updated_at = now
        except StreamError, CampaignNotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.exception(
                "Не удалось изменить фиксацию веса Offer %s",
                offer_link_id,
            )
            raise StreamStorageError("Не удалось изменить фиксацию веса") from exc

        return await self._load_campaign(campaign_id)

    async def cancel(self, campaign_id: uuid.UUID) -> Campaign:
        """Отменить локальные неотправленные изменения Offers."""
        try:
            async with self._session.begin():
                campaign = await select_campaign(self._session, campaign_id, for_update=True)
                self._ensure_published(campaign)
                self._ensure_cancelable(campaign)

                now = datetime.now(UTC)
                for stream in campaign.streams:
                    for offer in list(stream.offers):
                        if offer.sync_status == SyncStatus.UNKNOWN.value:
                            raise EditorStateConflictError(
                                "Нельзя отменить изменения при неизвестном "
                                "результате синхронизации; выполните Fetch"
                            )
                        if offer.sync_status == SyncStatus.PENDING_CREATE.value:
                            if (
                                offer.synced_is_archived is None
                                and offer.keitaro_offer_stream_id is None
                            ):
                                stream.offers.remove(offer)
                            else:
                                self._restore_snapshot(offer)
                        elif offer.sync_status in {
                            SyncStatus.PENDING_UPDATE.value,
                            SyncStatus.PENDING_DELETE.value,
                            SyncStatus.FAILED.value,
                        }:
                            if offer.synced_weight is None:
                                if (
                                    offer.keitaro_offer_stream_id is None
                                    and offer.sync_status != SyncStatus.PENDING_DELETE.value
                                ):
                                    stream.offers.remove(offer)
                                else:
                                    raise EditorStateConflictError(
                                        "Недостаточно данных для отмены изменения Offer"
                                    )
                            else:
                                self._restore_snapshot(offer)
                    stream.updated_at = now
                campaign.updated_at = now
        except StreamError, CampaignNotFoundError:
            raise
        except SQLAlchemyError as exc:
            logger.exception("Не удалось отменить изменения кампании %s", campaign_id)
            raise StreamStorageError("Не удалось отменить изменения") from exc

        logger.info("Локальные изменения кампании %s отменены", campaign_id)
        return await self._load_campaign(campaign_id)

    async def _load_campaign(self, campaign_id: uuid.UUID) -> Campaign:
        """Загрузить кампанию с потоками и Offers."""
        try:
            async with self._session.begin():
                campaign = await select_campaign(self._session, campaign_id)
        except SQLAlchemyError as exc:
            logger.exception("Не удалось получить кампанию %s", campaign_id)
            raise StreamStorageError("Не удалось получить кампанию") from exc
        return campaign

    @staticmethod
    def _ensure_published(campaign: Campaign) -> None:
        """Разрешить редактирование только опубликованной кампании."""
        if (
            campaign.publish_status != PublishStatus.PUBLISHED.value
            or campaign.keitaro_campaign_id is None
        ):
            raise CampaignStateConflictError(
                "Campaign Editor доступен только для опубликованной кампании",
                publish_status=campaign.publish_status,
            )

    @staticmethod
    def _require_offer_stream(stream: Stream) -> None:
        """Разрешить работу с Offers только в Offer Stream."""
        if stream.kind != StreamKind.OFFER.value:
            raise EditorStateConflictError("Offers можно изменять только в Offer Stream")

    @staticmethod
    def _ensure_no_unknown_offers(stream: Stream) -> None:
        """Запретить локальные изменения при неизвестном результате."""
        if any(offer.sync_status == SyncStatus.UNKNOWN.value for offer in stream.offers):
            raise EditorStateConflictError(
                "Есть Offer с неизвестным результатом синхронизации; сначала выполните Fetch"
            )

    @staticmethod
    def _ensure_cancelable(campaign: Campaign) -> None:
        """Проверить, что изменения можно безопасно отменить."""
        for stream in campaign.streams:
            if stream.sync_status == SyncStatus.UNKNOWN.value:
                raise EditorStateConflictError(
                    "Состояние потока неизвестно; сначала выполните Fetch"
                )
            for offer in stream.offers:
                if offer.sync_status == SyncStatus.UNKNOWN.value:
                    raise EditorStateConflictError(
                        "Состояние Offer неизвестно; сначала выполните Fetch"
                    )

    def _redistribute(self, stream: Stream) -> None:
        """Перераспределить веса и отметить изменённые Offers."""
        apply_redistribution(stream)

    @staticmethod
    def _restore_snapshot(offer: StreamOffer) -> None:
        """Восстановить последнее синхронизированное состояние Offer."""
        if offer.synced_weight is None:
            raise EditorStateConflictError("Недостаточно данных для отмены изменения Offer")
        offer.weight = offer.synced_weight
        offer.is_archived = bool(offer.synced_is_archived)
        offer.is_weight_locked = bool(offer.synced_is_weight_locked)
        if not offer.is_archived:
            offer.previous_weight = None
            offer.previous_is_weight_locked = None
        offer.sync_status = (
            SyncStatus.REMOVED.value if offer.is_archived else SyncStatus.SYNCED.value
        )
        offer.updated_at = datetime.now(UTC)
