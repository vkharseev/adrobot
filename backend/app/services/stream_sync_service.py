"""Получение и синхронизация потоков и Offers из Keitaro."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.keitaro_errors import (
    KeitaroConfigurationError,
    KeitaroError,
)
from app.clients.keitaro_protocol import KeitaroClientProtocol
from app.clients.keitaro_schemas import KeitaroOfferStream, KeitaroStream
from app.models.campaign import Campaign
from app.models.enums import PublishStatus, StreamKind, SyncStatus
from app.models.stream import Stream, StreamOffer
from app.services.campaign_errors import CampaignStateConflictError
from app.services.stream_errors import (
    StreamError,
    StreamStorageError,
    StreamSyncAmbiguousError,
)
from app.services.stream_mapping import (
    apply_remote_offer,
    apply_remote_stream,
    build_stream_create_payload,
    create_local_offer_from_remote,
    create_stream_from_remote,
    infer_remote_stream_kind,
    mark_offer_removed,
    match_remote_streams,
)
from app.services.stream_queries import select_campaign

logger = logging.getLogger(__name__)

ZERO = Decimal("0")


class StreamSyncService:
    """Получать потоки и Offers из Keitaro и обновлять локальную копию."""

    def __init__(
        self,
        session: AsyncSession,
        keitaro_client: KeitaroClientProtocol,
    ) -> None:
        self._session = session
        self._keitaro = keitaro_client

    async def fetch_streams(
        self,
        campaign_id: uuid.UUID,
    ) -> tuple[Campaign, list[str]]:
        """Выполнить Fetch Streams from KT для кампании."""
        warnings: list[str] = []
        try:
            async with self._session.begin():
                campaign = await select_campaign(
                    self._session,
                    campaign_id,
                    for_update=True,
                )
                self._ensure_published(campaign)
                remote_campaign_id = campaign.keitaro_campaign_id
                if remote_campaign_id is None:
                    raise CampaignStateConflictError(
                        "У кампании отсутствует keitaro_campaign_id",
                        publish_status=campaign.publish_status,
                    )

                remote_streams = await self._keitaro.get_campaign_streams(
                    remote_campaign_id,
                    demo_fetch=True,
                )
                matched_remote_ids: set[int] = set()

                for local_stream in list(campaign.streams):
                    candidates = match_remote_streams(local_stream, remote_streams)
                    if len(candidates) > 1:
                        raise StreamSyncAmbiguousError(
                            f"В Keitaro найдено несколько потоков для {local_stream.name}"
                        )
                    if candidates:
                        remote_stream = candidates[0]
                        matched_remote_ids.add(remote_stream.id)
                        apply_remote_stream(local_stream, remote_stream)
                        local_stream.sync_status = SyncStatus.SYNCED.value
                        self._sync_offers(
                            local_stream,
                            remote_stream,
                            warnings,
                        )
                    else:
                        created = await self._restore_missing_stream(
                            campaign,
                            local_stream,
                            warnings,
                        )
                        if created:
                            matched_remote_ids.add(created.id)

                for remote_stream in remote_streams:
                    if remote_stream.id in matched_remote_ids:
                        continue
                    kind = infer_remote_stream_kind(remote_stream)
                    if kind is None:
                        warnings.append(
                            f"Поток Keitaro {remote_stream.id} имеет "
                            "неподдерживаемый Adrobot тип и пропущен"
                        )
                        continue
                    local_stream = create_stream_from_remote(
                        campaign.id,
                        remote_stream,
                        kind,
                    )
                    local_stream.sync_status = SyncStatus.SYNCED.value
                    if kind is StreamKind.OFFER:
                        self._add_remote_offers(
                            local_stream,
                            remote_stream,
                            warnings,
                        )
                    elif remote_stream.offers:
                        warnings.append(
                            f"Geo Stream {remote_stream.id} содержит Offers; "
                            "они не перенесены в Adrobot"
                        )
                    campaign.streams.append(local_stream)
                    matched_remote_ids.add(remote_stream.id)

                await self._fill_missing_offer_names(campaign, warnings)
                campaign.updated_at = datetime.now(UTC)
        except StreamError, CampaignStateConflictError:
            raise
        except KeitaroConfigurationError:
            raise
        except SQLAlchemyError as exc:
            logger.exception("Не удалось сохранить результат Fetch кампании %s", campaign_id)
            raise StreamStorageError("Не удалось сохранить результат Fetch") from exc

        logger.info("Fetch потоков кампании %s завершён", campaign_id)
        return campaign, warnings

    async def _fill_missing_offer_names(
        self,
        campaign: Campaign,
        warnings: list[str],
    ) -> None:
        """Заполнить имена Offers из глобального каталога Keitaro."""
        offers = [offer for stream in campaign.streams for offer in stream.offers if not offer.name]
        if not offers:
            return
        try:
            catalog = await self._keitaro.get_offers()
        except KeitaroError as exc:
            warnings.append("Не удалось получить названия Offers из Keitaro")
            logger.warning(
                "Не удалось получить каталог Offers для кампании %s: %s",
                campaign.id,
                type(exc).__name__,
            )
            return
        names = {offer.id: offer.name.strip() for offer in catalog if offer.name}
        now = datetime.now(UTC)
        for offer in offers:
            name = names.get(offer.keitaro_offer_id)
            if not name:
                continue
            if len(name) > 255:
                warnings.append(
                    f"Название Offer {offer.keitaro_offer_id} длиннее 255 символов и не сохранено"
                )
                continue
            offer.name = name
            offer.updated_at = now

    async def _restore_missing_stream(
        self,
        campaign: Campaign,
        local_stream: Stream,
        warnings: list[str],
    ) -> KeitaroStream | None:
        """Создать отсутствующий в Keitaro поток по локальным данным."""
        remote_campaign_id = campaign.keitaro_campaign_id
        if remote_campaign_id is None:
            return None
        payload = build_stream_create_payload(
            remote_campaign_id,
            local_stream,
        )
        try:
            remote_stream = await self._keitaro.create_stream(payload)
        except KeitaroConfigurationError:
            raise
        except KeitaroError as exc:
            status = SyncStatus.UNKNOWN if exc.unknown_outcome else SyncStatus.FAILED
            local_stream.sync_status = status.value
            self._mark_offers_status(local_stream, status)
            warnings.append(f"Не удалось восстановить поток {local_stream.name}: {status.value}")
            logger.warning(
                "Не удалось восстановить поток %s кампании %s: %s",
                local_stream.name,
                campaign.id,
                type(exc).__name__,
            )
            return None

        apply_remote_stream(local_stream, remote_stream)
        local_stream.sync_status = SyncStatus.SYNCED.value
        self._apply_created_offers(local_stream, remote_stream, warnings)
        logger.info(
            "Поток %s кампании %s восстановлен в Keitaro, id=%s",
            local_stream.name,
            campaign.id,
            remote_stream.id,
        )
        return remote_stream

    def _sync_offers(
        self,
        local_stream: Stream,
        remote_stream: KeitaroStream,
        warnings: list[str],
    ) -> None:
        """Синхронизировать Offers потока с ответом Keitaro."""
        if local_stream.kind != StreamKind.OFFER.value:
            if remote_stream.offers:
                warnings.append(
                    f"Geo Stream {remote_stream.id} содержит Offers; они не перенесены в Adrobot"
                )
            return

        remote_by_id = {offer.offer_id: offer for offer in remote_stream.offers}
        local_by_id = {offer.keitaro_offer_id: offer for offer in local_stream.offers}

        for local_offer in list(local_stream.offers):
            remote_offer = remote_by_id.get(local_offer.keitaro_offer_id)
            if remote_offer is None:
                self._handle_missing_remote_offer(local_offer, warnings)
            else:
                self._handle_present_remote_offer(
                    local_offer,
                    remote_offer,
                    warnings,
                )

        for remote_offer in remote_stream.offers:
            if remote_offer.offer_id in local_by_id:
                continue
            local_stream.offers.append(
                create_local_offer_from_remote(local_stream.id, remote_offer)
            )

    def _handle_present_remote_offer(
        self,
        local_offer: StreamOffer,
        remote_offer: KeitaroOfferStream,
        warnings: list[str],
    ) -> None:
        """Обработать Offer, который присутствует в Keitaro."""
        status = local_offer.sync_status

        if status == SyncStatus.PENDING_CREATE.value:
            apply_remote_offer(local_offer, remote_offer)
            warnings.append(
                f"Offer {local_offer.keitaro_offer_id} уже существует в Keitaro; "
                "локальное добавление согласовано"
            )
            return
        if status == SyncStatus.UNKNOWN.value:
            self._update_snapshot(local_offer, remote_offer)
            if local_offer.is_archived:
                local_offer.sync_status = SyncStatus.PENDING_DELETE.value
                warnings.append(
                    f"Неопределённое удаление Offer "
                    f"{local_offer.keitaro_offer_id} будет повторено через Push"
                )
            else:
                apply_remote_offer(local_offer, remote_offer)
                warnings.append(
                    f"Неопределённый результат Offer "
                    f"{local_offer.keitaro_offer_id} согласован с Keitaro"
                )
            return
        if status in {
            SyncStatus.PENDING_UPDATE.value,
            SyncStatus.PENDING_DELETE.value,
            SyncStatus.FAILED.value,
        }:
            self._update_snapshot(local_offer, remote_offer)
            return
        if status in {SyncStatus.SYNCED.value, SyncStatus.REMOVED.value}:
            apply_remote_offer(local_offer, remote_offer)
            return

    def _handle_missing_remote_offer(
        self,
        local_offer: StreamOffer,
        warnings: list[str],
    ) -> None:
        """Обработать Offer, отсутствующий в Keitaro."""
        status = local_offer.sync_status
        if status in {
            SyncStatus.SYNCED.value,
            SyncStatus.PENDING_DELETE.value,
        }:
            mark_offer_removed(local_offer)
            return
        if status == SyncStatus.REMOVED.value:
            local_offer.keitaro_offer_stream_id = None
            local_offer.is_archived = True
            local_offer.weight = ZERO
            return
        if status == SyncStatus.PENDING_CREATE.value:
            local_offer.keitaro_offer_stream_id = None
            return
        if status == SyncStatus.UNKNOWN.value:
            if local_offer.is_archived:
                mark_offer_removed(local_offer)
            else:
                local_offer.keitaro_offer_stream_id = None
                local_offer.sync_status = SyncStatus.PENDING_CREATE.value
                local_offer.updated_at = datetime.now(UTC)
                warnings.append(
                    f"Неопределённое создание Offer "
                    f"{local_offer.keitaro_offer_id} будет повторено через Push"
                )
            return
        warnings.append(
            f"Offer {local_offer.keitaro_offer_id} отсутствует в Keitaro, "
            "но имеет локальные изменения; данные сохранены"
        )

    def _apply_created_offers(
        self,
        local_stream: Stream,
        remote_stream: KeitaroStream,
        warnings: list[str],
    ) -> None:
        """Применить Offers из ответа на создание потока."""
        remote_by_id = {offer.offer_id: offer for offer in remote_stream.offers}
        for local_offer in list(local_stream.offers):
            remote_offer = remote_by_id.get(local_offer.keitaro_offer_id)
            if remote_offer is None:
                if local_offer.is_archived:
                    continue
                local_offer.sync_status = SyncStatus.FAILED.value
                warnings.append(
                    f"Offer {local_offer.keitaro_offer_id} не найден в ответе "
                    "Keitaro после создания потока"
                )
            else:
                apply_remote_offer(local_offer, remote_offer)
        for remote_offer in remote_stream.offers:
            if any(
                offer.keitaro_offer_id == remote_offer.offer_id for offer in local_stream.offers
            ):
                continue
            local_stream.offers.append(
                create_local_offer_from_remote(local_stream.id, remote_offer)
            )

    def _add_remote_offers(
        self,
        local_stream: Stream,
        remote_stream: KeitaroStream,
        warnings: list[str],
    ) -> None:
        """Добавить Offers нового удалённого потока."""
        for remote_offer in remote_stream.offers:
            local_stream.offers.append(
                create_local_offer_from_remote(local_stream.id, remote_offer)
            )
        if not remote_stream.offers:
            warnings.append(f"В новом Offer Stream {remote_stream.id} нет Offers")

    @staticmethod
    def _update_snapshot(
        local_offer: StreamOffer,
        remote_offer: KeitaroOfferStream,
    ) -> None:
        """Обновить снимок последнего состояния, не меняя локальные данные."""
        if remote_offer.share is not None:
            local_offer.synced_weight = Decimal(remote_offer.share)
        local_offer.synced_is_archived = remote_offer.state == "disabled"
        local_offer.keitaro_offer_stream_id = remote_offer.id

    @staticmethod
    def _mark_offers_status(stream: Stream, status: SyncStatus) -> None:
        """Установить состояние Offers при ошибке потока."""
        now = datetime.now(UTC)
        for offer in stream.offers:
            if offer.sync_status == SyncStatus.REMOVED.value:
                continue
            offer.sync_status = status.value
            offer.updated_at = now

    @staticmethod
    def _ensure_published(campaign: Campaign) -> None:
        """Проверить, что кампания опубликована в Keitaro."""
        if (
            campaign.publish_status != PublishStatus.PUBLISHED.value
            or campaign.keitaro_campaign_id is None
        ):
            raise CampaignStateConflictError(
                "Fetch доступен только для опубликованной кампании",
                publish_status=campaign.publish_status,
            )
