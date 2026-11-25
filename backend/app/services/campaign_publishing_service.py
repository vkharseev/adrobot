"""Сервис публикации стартового набора кампании в Keitaro."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.clients.keitaro_errors import (
    KeitaroConfigurationError,
    KeitaroError,
    KeitaroHTTPError,
    KeitaroTimeoutError,
)
from app.clients.keitaro_protocol import KeitaroClientProtocol
from app.clients.keitaro_schemas import (
    KeitaroCampaign,
    KeitaroCampaignCreate,
    KeitaroFilterRequest,
    KeitaroStream,
    KeitaroStreamCreate,
    KeitaroStreamUpdate,
)
from app.models.campaign import Campaign
from app.models.enums import CampaignState, PublishStatus, StreamKind, SyncStatus
from app.models.stream import Stream
from app.services.campaign_errors import (
    CampaignError,
    CampaignNotFoundError,
    CampaignPublishFailedError,
    CampaignPublishOutcomeUnknownError,
    CampaignPublishSaveError,
    CampaignReconcileAmbiguousError,
    CampaignReconcileIncompleteError,
    CampaignStateConflictError,
    CampaignStorageError,
)
from app.services.stream_mapping import build_offer_requests

logger = logging.getLogger(__name__)

RECONCILE_PAGE_SIZE: Final = 100
RECONCILE_MAX_PAGES: Final = 1000
GEO_ACTION_PAYLOAD: Final = "https://google.com"
PUBLISHABLE_STATUSES: Final = frozenset(
    {
        PublishStatus.DRAFT.value,
        PublishStatus.PUBLICATION_FAILED.value,
    }
)
RECONCILABLE_STATUSES: Final = frozenset(
    {
        PublishStatus.PUBLISHING.value,
        PublishStatus.PUBLICATION_FAILED.value,
        PublishStatus.PUBLICATION_UNKNOWN.value,
    }
)


class CampaignPublishingService:
    """Публиковать кампанию и её стартовые потоки, проверять результат."""

    def __init__(
        self,
        session: AsyncSession,
        keitaro_client: KeitaroClientProtocol,
    ) -> None:
        self._session = session
        self._keitaro = keitaro_client

    async def publish_campaign(self, campaign_id: uuid.UUID) -> Campaign:
        """Опубликовать кампанию, Geo Stream и Offer Stream в Keitaro."""
        campaign = await self._load_campaign_details(campaign_id)
        if campaign.publish_status == PublishStatus.PUBLISHED.value:
            raise self._state_conflict(campaign)
        if campaign.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value:
            campaign = await self.reconcile_campaign(campaign_id)
            if campaign.publish_status == PublishStatus.PUBLISHED.value:
                return campaign
            if campaign.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value:
                raise CampaignStateConflictError(
                    "Результат предыдущей публикации всё ещё неизвестен; повторите проверку позже",
                    publish_status=campaign.publish_status,
                )

        campaign = await self._claim_for_publish(campaign_id)
        logger.info(
            "Публикация кампании id=%s alias=%s в Keitaro",
            campaign.id,
            campaign.alias,
        )

        if campaign.keitaro_campaign_id is None:
            remote_campaign_id = await self._ensure_campaign_created(campaign)
        else:
            remote_campaign_id = campaign.keitaro_campaign_id

        overall, timed_out = await self._publish_streams(
            campaign,
            remote_campaign_id,
        )
        if overall == PublishStatus.PUBLISHED:
            return await self._set_campaign_status(
                campaign,
                PublishStatus.PUBLISHED,
                published=True,
            )

        failed_names = self._failed_names(campaign)
        suffix = f": {', '.join(failed_names)}" if failed_names else ""
        if overall == PublishStatus.PUBLICATION_UNKNOWN:
            await self._set_campaign_status(
                campaign,
                PublishStatus.PUBLICATION_UNKNOWN,
            )
            raise CampaignPublishOutcomeUnknownError(
                "Не удалось подтвердить результат публикации потоков"
                + suffix
                + ". Выполните проверку состояния кампании.",
                timed_out=timed_out,
            )

        await self._set_campaign_status(
            campaign,
            PublishStatus.PUBLICATION_FAILED,
        )
        raise CampaignPublishFailedError(
            "Не удалось опубликовать один или несколько потоков" + suffix
        )

    async def reconcile_campaign(self, campaign_id: uuid.UUID) -> Campaign:
        """Проверить фактическое состояние кампании и её потоков в Keitaro."""
        campaign = await self._load_campaign_details(campaign_id)
        if campaign.publish_status == PublishStatus.PUBLISHED.value:
            return campaign
        if campaign.publish_status not in RECONCILABLE_STATUSES:
            raise CampaignStateConflictError(
                "Проверка результата доступна только после попытки публикации",
                publish_status=campaign.publish_status,
            )

        if campaign.keitaro_campaign_id is None:
            matches = await self._find_remote_campaigns(campaign.alias)
            if len(matches) > 1:
                logger.error(
                    "В Keitaro найдено несколько кампаний с alias=%s",
                    campaign.alias,
                )
                raise CampaignReconcileAmbiguousError(
                    "В Keitaro найдено несколько кампаний с одинаковым alias; "
                    "автоматическая проверка невозможна"
                )
            if not matches:
                return await self._set_campaign_status(
                    campaign,
                    PublishStatus.PUBLICATION_FAILED,
                )
            campaign.keitaro_campaign_id = matches[0].id
            campaign.updated_at = datetime.now(UTC)
            await self._commit_remote_result(
                campaign,
                message="Идентификатор кампании Keitaro не сохранён",
                remote_id=matches[0].id,
            )
            remote_campaign_id = matches[0].id
        else:
            remote_campaign_id = campaign.keitaro_campaign_id

        remote_streams = await self._keitaro.get_campaign_streams(remote_campaign_id)
        assignments: list[tuple[Stream, KeitaroStream | None]] = []
        for local_stream in campaign.streams:
            candidates = self._match_remote_streams(local_stream, remote_streams)
            if len(candidates) > 1:
                raise CampaignReconcileAmbiguousError(
                    f"В Keitaro найдено несколько потоков для {local_stream.name}"
                )
            assignments.append((local_stream, candidates[0] if candidates else None))

        for local_stream, remote_stream in assignments:
            if remote_stream is None:
                self._mark_stream_status(local_stream, SyncStatus.FAILED)
                continue
            local_stream.keitaro_stream_id = remote_stream.id
            local_stream.sync_status = SyncStatus.SYNCED.value
            local_stream.updated_at = datetime.now(UTC)
            self._apply_remote_offers(
                local_stream,
                remote_stream,
                missing_status=SyncStatus.FAILED,
            )

        overall = self._compute_overall_status(campaign)
        return await self._set_campaign_status(
            campaign,
            overall,
            published=overall == PublishStatus.PUBLISHED,
        )

    async def _claim_for_publish(self, campaign_id: uuid.UUID) -> Campaign:
        """Атомарно перевести кампанию в состояние publishing."""
        try:
            async with self._session.begin():
                result = await self._session.execute(
                    select(Campaign)
                    .options(selectinload(Campaign.streams).selectinload(Stream.offers))
                    .where(Campaign.id == campaign_id)
                    .with_for_update()
                )
                campaign = result.scalar_one_or_none()
                if campaign is None:
                    raise CampaignNotFoundError(campaign_id)
                if campaign.state != CampaignState.ACTIVE.value:
                    raise CampaignStateConflictError(
                        "Нельзя публиковать архивированную кампанию",
                        publish_status=campaign.publish_status,
                    )
                if campaign.publish_status not in PUBLISHABLE_STATUSES:
                    raise self._state_conflict(campaign)
                campaign.publish_status = PublishStatus.PUBLISHING.value
                campaign.updated_at = datetime.now(UTC)
            return campaign
        except CampaignError:
            raise
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.exception(
                "Не удалось перевести кампанию id=%s в состояние публикации",
                campaign_id,
            )
            raise CampaignStorageError("Не удалось изменить состояние кампании") from exc

    async def _load_campaign_details(self, campaign_id: uuid.UUID) -> Campaign:
        """Загрузить кампанию вместе с потоками и офферами."""
        try:
            async with self._session.begin():
                result = await self._session.execute(
                    select(Campaign)
                    .options(selectinload(Campaign.streams).selectinload(Stream.offers))
                    .where(Campaign.id == campaign_id)
                )
                campaign = result.scalar_one_or_none()
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.exception(
                "Не удалось получить кампанию id=%s для публикации",
                campaign_id,
            )
            raise CampaignStorageError("Не удалось получить кампанию") from exc

        if campaign is None:
            raise CampaignNotFoundError(campaign_id)
        return campaign

    async def _ensure_campaign_created(self, campaign: Campaign) -> int:
        """Создать кампанию в Keitaro и сохранить её идентификатор."""
        payload = KeitaroCampaignCreate(
            alias=campaign.alias,
            name=campaign.name,
            domain_id=campaign.domain_id,
            group_id=campaign.group_id,
            traffic_source_id=campaign.traffic_source_id,
        )
        try:
            remote_campaign = await self._keitaro.create_campaign(payload)
        except KeitaroConfigurationError:
            raise
        except KeitaroError as exc:
            await self._record_campaign_error(campaign, exc)
            if exc.unknown_outcome:
                raise CampaignPublishOutcomeUnknownError(
                    self._unknown_campaign_message(exc),
                    timed_out=isinstance(exc, KeitaroTimeoutError),
                ) from exc
            raise CampaignPublishFailedError(
                self._confirmed_campaign_message(exc),
                status_code=(exc.status_code if isinstance(exc, KeitaroHTTPError) else None),
            ) from exc

        campaign.keitaro_campaign_id = remote_campaign.id
        campaign.updated_at = datetime.now(UTC)
        await self._commit_remote_result(
            campaign,
            message="Кампания создана в Keitaro, но идентификатор не сохранён",
            remote_id=remote_campaign.id,
        )
        logger.info(
            "Кампания id=%s создана в Keitaro, keitaro_campaign_id=%s",
            campaign.id,
            remote_campaign.id,
        )
        return remote_campaign.id

    async def _publish_streams(
        self,
        campaign: Campaign,
        remote_campaign_id: int,
    ) -> tuple[PublishStatus, bool]:
        """Создать или обновить стартовые потоки кампании."""
        has_unknown = False
        timed_out = False
        for stream in campaign.streams:
            if self._stream_fully_synced(stream):
                continue
            if stream.sync_status == SyncStatus.UNKNOWN.value:
                has_unknown = True
                continue
            if stream.keitaro_stream_id is not None:
                if stream.kind == StreamKind.OFFER.value:
                    outcome, stream_timed_out = await self._update_offer_stream(
                        stream,
                        campaign,
                    )
                else:
                    stream.sync_status = SyncStatus.SYNCED.value
                    stream.updated_at = datetime.now(UTC)
                    await self._save_stream_state(stream, campaign)
                    outcome, stream_timed_out = (
                        SyncStatus.SYNCED.value,
                        False,
                    )
            else:
                outcome, stream_timed_out = await self._create_stream(
                    stream,
                    remote_campaign_id,
                    campaign,
                )
            timed_out = timed_out or stream_timed_out
            if outcome == SyncStatus.UNKNOWN.value:
                has_unknown = True

        if has_unknown:
            return PublishStatus.PUBLICATION_UNKNOWN, timed_out
        return self._compute_overall_status(campaign), timed_out

    async def _create_stream(
        self,
        stream: Stream,
        remote_campaign_id: int,
        campaign: Campaign,
    ) -> tuple[str, bool]:
        """Создать поток в Keitaro и сохранить результат."""
        payload = self._build_stream_create_payload(stream, remote_campaign_id)
        try:
            remote_stream = await self._keitaro.create_stream(payload)
        except KeitaroConfigurationError:
            raise
        except KeitaroError as exc:
            status = SyncStatus.UNKNOWN if exc.unknown_outcome else SyncStatus.FAILED
            self._mark_stream_status(stream, status)
            await self._save_stream_state(stream, campaign)
            return status.value, isinstance(exc, KeitaroTimeoutError)

        stream.keitaro_stream_id = remote_stream.id
        stream.sync_status = SyncStatus.SYNCED.value
        stream.updated_at = datetime.now(UTC)
        self._apply_remote_offers(
            stream,
            remote_stream,
            missing_status=SyncStatus.PENDING_CREATE,
        )
        await self._save_stream_state(stream, campaign)
        logger.info(
            "Поток %s кампании id=%s создан в Keitaro, keitaro_stream_id=%s",
            stream.name,
            campaign.id,
            remote_stream.id,
        )

        if stream.kind == StreamKind.OFFER.value and not self._stream_offers_synced(stream):
            return await self._update_offer_stream(stream, campaign)

        return SyncStatus.SYNCED.value, False

    async def _update_offer_stream(
        self,
        stream: Stream,
        campaign: Campaign,
    ) -> tuple[str, bool]:
        """Обновить состав Offers существующего Offer Stream."""
        if stream.keitaro_stream_id is None:
            return SyncStatus.FAILED.value, False

        stream.sync_status = SyncStatus.SYNCED.value
        stream.updated_at = datetime.now(UTC)
        payload = KeitaroStreamUpdate(offers=build_offer_requests(stream))
        try:
            remote_stream = await self._keitaro.update_stream(
                stream.keitaro_stream_id,
                payload,
            )
        except KeitaroConfigurationError:
            raise
        except KeitaroError as exc:
            status = SyncStatus.UNKNOWN if exc.unknown_outcome else SyncStatus.FAILED
            self._mark_offers_status(stream, status)
            await self._save_stream_state(stream, campaign)
            return status.value, isinstance(exc, KeitaroTimeoutError)

        self._apply_remote_offers(
            stream,
            remote_stream,
            missing_status=SyncStatus.FAILED,
        )
        await self._save_stream_state(stream, campaign)
        if self._stream_offers_synced(stream):
            return SyncStatus.SYNCED.value, False
        return SyncStatus.FAILED.value, False

    def _build_stream_create_payload(
        self,
        stream: Stream,
        remote_campaign_id: int,
    ) -> KeitaroStreamCreate:
        """Сформировать запрос создания потока в Keitaro."""
        return KeitaroStreamCreate(
            campaign_id=remote_campaign_id,
            type=stream.keitaro_type,
            name=stream.name,
            stream_schema=stream.stream_schema,
            action_type=stream.action_type,
            action_payload=stream.action_payload,
            filters=[KeitaroFilterRequest(**item) for item in (stream.filters or [])],
            offers=build_offer_requests(stream),
        )

    def _apply_remote_offers(
        self,
        stream: Stream,
        remote_stream: KeitaroStream,
        *,
        missing_status: SyncStatus,
    ) -> None:
        """Сопоставить Offers из ответа Keitaro с локальными записями."""
        remote_by_offer_id = {offer.offer_id: offer for offer in remote_stream.offers}
        for local_offer in stream.offers:
            remote_offer = remote_by_offer_id.get(local_offer.keitaro_offer_id)
            if remote_offer is None:
                local_offer.keitaro_offer_stream_id = None
                local_offer.sync_status = missing_status.value
            else:
                local_offer.keitaro_offer_stream_id = remote_offer.id
                local_offer.sync_status = SyncStatus.SYNCED.value
                if remote_offer.share is not None:
                    local_offer.weight = Decimal(remote_offer.share)
                local_offer.is_archived = remote_offer.state == "disabled"
                local_offer.synced_weight = local_offer.weight
                local_offer.synced_is_archived = local_offer.is_archived
                local_offer.synced_is_weight_locked = local_offer.is_weight_locked
                local_offer.previous_weight = None
            local_offer.updated_at = datetime.now(UTC)

    def _mark_stream_status(self, stream: Stream, status: SyncStatus) -> None:
        """Установить состояние синхронизации потока и его Offers."""
        stream.sync_status = status.value
        stream.updated_at = datetime.now(UTC)
        self._mark_offers_status(stream, status)

    def _mark_offers_status(self, stream: Stream, status: SyncStatus) -> None:
        """Установить состояние синхронизации Offers потока."""
        for offer in stream.offers:
            offer.sync_status = status.value
            offer.updated_at = datetime.now(UTC)

    def _stream_offers_synced(self, stream: Stream) -> bool:
        """Проверить, все ли Offers потока синхронизированы."""
        return all(offer.sync_status == SyncStatus.SYNCED.value for offer in stream.offers)

    def _stream_fully_synced(self, stream: Stream) -> bool:
        """Проверить, синхронизирован ли поток вместе с Offers."""
        return stream.sync_status == SyncStatus.SYNCED.value and self._stream_offers_synced(stream)

    def _compute_overall_status(self, campaign: Campaign) -> PublishStatus:
        """Вычислить общий статус публикации стартового набора."""
        if not campaign.streams:
            return PublishStatus.PUBLICATION_FAILED

        statuses: list[str] = []
        for stream in campaign.streams:
            statuses.append(stream.sync_status)
            statuses.extend(offer.sync_status for offer in stream.offers)

        if SyncStatus.UNKNOWN.value in statuses:
            return PublishStatus.PUBLICATION_UNKNOWN
        if all(status == SyncStatus.SYNCED.value for status in statuses):
            return PublishStatus.PUBLISHED
        return PublishStatus.PUBLICATION_FAILED

    def _failed_names(self, campaign: Campaign) -> list[str]:
        """Вернуть названия потоков с несинхронизированными элементами."""
        names: list[str] = []
        for stream in campaign.streams:
            if self._stream_fully_synced(stream):
                continue
            names.append(stream.name)
        return names

    async def _set_campaign_status(
        self,
        campaign: Campaign,
        status: PublishStatus,
        *,
        published: bool = False,
    ) -> Campaign:
        """Сохранить общий статус публикации и вернуть детали кампании."""
        campaign.publish_status = status.value
        campaign.published_at = datetime.now(UTC) if published else None
        campaign.updated_at = datetime.now(UTC)
        await self._commit_remote_result(
            campaign,
            message="Не удалось сохранить итоговый статус публикации",
            remote_id=campaign.keitaro_campaign_id,
        )
        return await self._load_campaign_details(campaign.id)

    async def _record_campaign_error(
        self,
        campaign: Campaign,
        exc: KeitaroError,
    ) -> None:
        """Сохранить подтверждённую ошибку или неопределённый результат."""
        campaign.publish_status = (
            PublishStatus.PUBLICATION_UNKNOWN.value
            if exc.unknown_outcome
            else PublishStatus.PUBLICATION_FAILED.value
        )
        campaign.updated_at = datetime.now(UTC)
        await self._commit_remote_result(
            campaign,
            message="Не удалось сохранить состояние публикации кампании",
            remote_id=campaign.keitaro_campaign_id,
        )
        logger.warning(
            "Публикация кампании id=%s завершилась ошибкой Keitaro: %s (unknown_outcome=%s)",
            campaign.id,
            type(exc).__name__,
            exc.unknown_outcome,
        )

    async def _save_stream_state(
        self,
        stream: Stream,
        campaign: Campaign,
    ) -> None:
        """Сохранить состояние потока в БД."""
        await self._commit_remote_result(
            campaign,
            message=f"Не удалось сохранить результат публикации потока {stream.name}",
            remote_id=stream.keitaro_stream_id,
        )

    async def _commit_remote_result(
        self,
        campaign: Campaign,
        *,
        message: str,
        remote_id: int | None,
    ) -> None:
        """Зафиксировать результат удалённой операции."""
        campaign_id = campaign.id
        alias = campaign.alias
        try:
            await self._session.commit()
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.exception(
                "%s (campaign_id=%s alias=%s remote_id=%s)",
                message,
                campaign_id,
                alias,
                remote_id,
            )
            raise CampaignPublishSaveError(message) from exc

    async def _find_remote_campaigns(self, alias: str) -> list[KeitaroCampaign]:
        """Найти все кампании Keitaro с указанным alias."""
        matches: list[KeitaroCampaign] = []
        offset = 0
        for _ in range(RECONCILE_MAX_PAGES):
            page = await self._keitaro.get_campaigns(
                offset=offset,
                limit=RECONCILE_PAGE_SIZE,
            )
            matches.extend(campaign for campaign in page if campaign.alias == alias)
            if len(matches) > 1:
                return matches
            if len(page) < RECONCILE_PAGE_SIZE:
                return matches
            offset += len(page)

        raise CampaignReconcileIncompleteError("Не удалось получить полный список кампаний Keitaro")

    def _match_remote_streams(
        self,
        local_stream: Stream,
        remote_streams: list[KeitaroStream],
    ) -> list[KeitaroStream]:
        """Найти удалённые потоки, соответствующие локальному потоку."""
        if local_stream.kind == StreamKind.GEO.value:
            return [
                remote
                for remote in remote_streams
                if self._is_geo_stream_match(local_stream, remote)
            ]
        return [
            remote
            for remote in remote_streams
            if remote.stream_schema == "landings" and remote.action_type == "http"
        ]

    @staticmethod
    def _is_geo_stream_match(
        local_stream: Stream,
        remote_stream: KeitaroStream,
    ) -> bool:
        """Проверить соответствие Geo Stream по фильтру страны."""
        if (
            remote_stream.stream_schema != "redirect"
            or remote_stream.action_type != "http"
            or remote_stream.action_payload != GEO_ACTION_PAYLOAD
        ):
            return False
        return any(
            stream_filter.name == "country"
            and stream_filter.mode == "accept"
            and local_stream.geo_code in stream_filter.payload
            for stream_filter in remote_stream.filters
        )

    @staticmethod
    def _state_conflict(campaign: Campaign) -> CampaignStateConflictError:
        """Сформировать ошибку для недопустимого статуса публикации."""
        if campaign.publish_status == PublishStatus.PUBLISHED.value:
            message = "Кампания уже опубликована в Keitaro"
        elif campaign.publish_status == PublishStatus.PUBLISHING.value:
            message = "Публикация кампании уже выполняется"
        elif campaign.publish_status == PublishStatus.PUBLICATION_UNKNOWN.value:
            message = (
                "Результат предыдущей публикации неизвестен; "
                "выполните проверку состояния публикации"
            )
        else:
            message = f"Публикация недопустима в состоянии {campaign.publish_status}"
        return CampaignStateConflictError(
            message,
            publish_status=campaign.publish_status,
        )

    @staticmethod
    def _unknown_campaign_message(exc: KeitaroError) -> str:
        """Сформировать безопасное описание неопределённого результата."""
        if isinstance(exc, KeitaroTimeoutError):
            return (
                "Keitaro не ответил вовремя при создании кампании. "
                "Результат неизвестен; выполните проверку состояния."
            )
        return (
            "Не удалось получить подтверждение создания кампании в Keitaro. "
            "Результат неизвестен; выполните проверку состояния."
        )

    @staticmethod
    def _confirmed_campaign_message(exc: KeitaroError) -> str:
        """Сформировать безопасное описание подтверждённой ошибки."""
        if isinstance(exc, KeitaroHTTPError):
            message = f"Keitaro отклонил создание кампании (HTTP {exc.status_code})"
            if exc.error_message:
                return f"{message}: {exc.error_message}"
            return message
        return "Keitaro отклонил создание кампании"
