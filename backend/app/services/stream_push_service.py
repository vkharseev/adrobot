"""Отправка накопленных изменений Campaign Editor в Keitaro."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.keitaro_errors import (
    KeitaroConfigurationError,
    KeitaroError,
)
from app.clients.keitaro_protocol import KeitaroClientProtocol
from app.clients.keitaro_schemas import (
    KeitaroOfferStream,
    KeitaroStream,
    KeitaroStreamUpdate,
)
from app.models.campaign import Campaign
from app.models.enums import PublishStatus, StreamKind, SyncStatus
from app.models.stream import Stream, StreamOffer
from app.services.campaign_errors import CampaignStateConflictError
from app.services.stream_errors import (
    StreamRemoteConflictError,
    StreamStorageError,
)
from app.services.stream_mapping import (
    apply_redistribution,
    apply_remote_offer,
    apply_remote_stream,
    build_offer_requests,
    build_stream_create_payload,
    create_local_offer_from_remote,
    mark_offer_removed,
)
from app.services.stream_queries import select_campaign

logger = logging.getLogger(__name__)

ZERO = Decimal("0")


@dataclass(slots=True, frozen=True)
class PushIssue:
    """Ошибка обработки потока или Offer при Push."""

    message: str
    code: str
    stream_id: uuid.UUID | None = None
    stream_name: str | None = None
    offer_link_id: uuid.UUID | None = None
    keitaro_offer_id: int | None = None


@dataclass(slots=True)
class PushReport:
    """Итог Push to KT."""

    attempted: int = 0
    succeeded: int = 0
    issues: list[PushIssue] = field(default_factory=list)


class StreamPushService:
    """Отправлять ожидающие изменения потоков и Offers в Keitaro."""

    def __init__(
        self,
        session: AsyncSession,
        keitaro_client: KeitaroClientProtocol,
    ) -> None:
        self._session = session
        self._keitaro = keitaro_client

    async def push_streams(
        self,
        campaign_id: uuid.UUID,
    ) -> tuple[Campaign, PushReport]:
        """Выполнить Push to KT для кампании."""
        report = PushReport()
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

                for stream in list(campaign.streams):
                    if not self._needs_push(stream):
                        continue
                    report.attempted += 1
                    if stream.keitaro_stream_id is None:
                        await self._create_stream(
                            campaign,
                            stream,
                            remote_campaign_id,
                            report,
                        )
                    else:
                        await self._push_existing_stream(stream, report)
                    if not self._has_pending_changes(stream):
                        report.succeeded += 1

                campaign.updated_at = datetime.now(UTC)
        except KeitaroConfigurationError:
            raise
        except SQLAlchemyError as exc:
            logger.exception("Не удалось сохранить результат Push кампании %s", campaign_id)
            raise StreamStorageError("Не удалось сохранить результат Push") from exc

        logger.info(
            "Push кампании %s завершён: попыток=%s успешно=%s ошибок=%s",
            campaign_id,
            report.attempted,
            report.succeeded,
            len(report.issues),
        )
        return campaign, report

    async def _create_stream(
        self,
        campaign: Campaign,
        stream: Stream,
        remote_campaign_id: int,
        report: PushReport,
    ) -> None:
        """Создать отсутствующий в Keitaro поток."""
        if stream.sync_status == SyncStatus.UNKNOWN.value and stream.keitaro_stream_id is None:
            report.issues.append(
                self._issue_for_stream(
                    stream,
                    "Результат создания потока неизвестен; выполните Fetch",
                    "unknown",
                )
            )
            return
        payload = build_stream_create_payload(remote_campaign_id, stream)
        try:
            remote_stream = await self._keitaro.create_stream(payload)
        except KeitaroConfigurationError:
            raise
        except KeitaroError as exc:
            self._mark_pending_status(
                stream,
                SyncStatus.UNKNOWN if exc.unknown_outcome else SyncStatus.FAILED,
            )
            report.issues.append(
                self._issue_for_stream(
                    stream,
                    "Не удалось создать поток в Keitaro",
                    "unknown" if exc.unknown_outcome else "remote_error",
                )
            )
            logger.warning(
                "Ошибка создания потока %s кампании %s: %s",
                stream.name,
                campaign.id,
                type(exc).__name__,
            )
            return

        apply_remote_stream(stream, remote_stream)
        stream.sync_status = SyncStatus.SYNCED.value
        self._apply_created_offers(stream, remote_stream, report)

    async def _push_existing_stream(
        self,
        stream: Stream,
        report: PushReport,
    ) -> None:
        """Обновить существующий поток через read-modify-write."""
        if stream.keitaro_stream_id is None:
            return
        try:
            remote_stream = await self._keitaro.get_stream(stream.keitaro_stream_id)
        except KeitaroConfigurationError:
            raise
        except KeitaroError as exc:
            self._mark_pending_status(
                stream,
                SyncStatus.UNKNOWN if exc.unknown_outcome else SyncStatus.FAILED,
            )
            report.issues.append(
                self._issue_for_stream(
                    stream,
                    "Не удалось получить поток из Keitaro",
                    "unknown" if exc.unknown_outcome else "remote_error",
                )
            )
            return

        try:
            self._reconcile_preflight(stream, remote_stream)
        except StreamRemoteConflictError as exc:
            report.issues.append(self._issue_for_stream(stream, str(exc), "remote_conflict"))
            return

        if all(
            offer.sync_status in {SyncStatus.SYNCED.value, SyncStatus.REMOVED.value}
            for offer in stream.offers
        ):
            stream.sync_status = SyncStatus.SYNCED.value
            return

        apply_redistribution(stream)
        payload = KeitaroStreamUpdate(offers=build_offer_requests(stream))
        try:
            updated_stream = await self._keitaro.update_stream(
                stream.keitaro_stream_id,
                payload,
            )
        except KeitaroConfigurationError:
            raise
        except KeitaroError as exc:
            status = SyncStatus.UNKNOWN if exc.unknown_outcome else SyncStatus.FAILED
            self._mark_pending_status(stream, status)
            report.issues.append(
                self._issue_for_stream(
                    stream,
                    "Не удалось обновить Offers потока в Keitaro",
                    "unknown" if exc.unknown_outcome else "remote_error",
                )
            )
            return

        self._apply_push_response(stream, updated_stream, report)
        self._update_stream_status(stream)

    def _reconcile_preflight(
        self,
        stream: Stream,
        remote_stream: KeitaroStream,
    ) -> None:
        """Проверить конфликты и согласовать однозначные состояния."""
        if stream.kind != StreamKind.OFFER.value:
            return

        remote_by_id = {offer.offer_id: offer for offer in remote_stream.offers}
        local_by_id = {offer.keitaro_offer_id: offer for offer in stream.offers}

        unknown_remote = [offer_id for offer_id in remote_by_id if offer_id not in local_by_id]
        if unknown_remote:
            raise StreamRemoteConflictError(
                "В Keitaro есть Offers, которых нет в Adrobot; выполните Fetch"
            )

        for local_offer in stream.offers:
            remote_offer = remote_by_id.get(local_offer.keitaro_offer_id)
            status = local_offer.sync_status

            if status == SyncStatus.UNKNOWN.value:
                if local_offer.is_archived and remote_offer is None:
                    mark_offer_removed(local_offer)
                elif not local_offer.is_archived and remote_offer is not None:
                    apply_remote_offer(local_offer, remote_offer)
                elif local_offer.is_archived:
                    local_offer.sync_status = SyncStatus.PENDING_DELETE.value
                else:
                    local_offer.sync_status = SyncStatus.PENDING_CREATE.value
                continue

            if status == SyncStatus.PENDING_CREATE.value:
                if remote_offer is not None:
                    if local_offer.is_archived:
                        apply_remote_offer(local_offer, remote_offer)
                    continue
                continue

            if status == SyncStatus.PENDING_UPDATE.value:
                if remote_offer is None:
                    raise StreamRemoteConflictError(
                        f"Offer {local_offer.keitaro_offer_id} удалён в Keitaro; выполните Fetch"
                    )
                if local_offer.is_archived != (remote_offer.state == "disabled"):
                    raise StreamRemoteConflictError(
                        f"Состояние Offer {local_offer.keitaro_offer_id} "
                        "изменилось в Keitaro; выполните Fetch"
                    )
                self._ensure_no_remote_weight_drift(local_offer, remote_offer)
                continue

            if status == SyncStatus.FAILED.value:
                if local_offer.is_archived:
                    if remote_offer is None:
                        mark_offer_removed(local_offer)
                    else:
                        local_offer.sync_status = SyncStatus.PENDING_DELETE.value
                    continue
                if remote_offer is None:
                    continue
                if remote_offer.state == "disabled":
                    raise StreamRemoteConflictError(
                        f"Offer {local_offer.keitaro_offer_id} отключён в Keitaro; выполните Fetch"
                    )
                self._ensure_no_remote_weight_drift(local_offer, remote_offer)
                continue

            if status == SyncStatus.PENDING_DELETE.value:
                if remote_offer is None:
                    mark_offer_removed(local_offer)
                continue

            if status == SyncStatus.SYNCED.value:
                if remote_offer is None:
                    raise StreamRemoteConflictError(
                        f"Offer {local_offer.keitaro_offer_id} удалён в Keitaro; выполните Fetch"
                    )
                if local_offer.is_archived != (remote_offer.state == "disabled"):
                    raise StreamRemoteConflictError(
                        f"Состояние Offer {local_offer.keitaro_offer_id} "
                        "изменилось в Keitaro; выполните Fetch"
                    )
                if (
                    not local_offer.is_archived
                    and remote_offer.share is not None
                    and Decimal(remote_offer.share) != local_offer.weight
                ):
                    raise StreamRemoteConflictError(
                        f"Вес Offer {local_offer.keitaro_offer_id} изменён в Keitaro; "
                        "выполните Fetch"
                    )
                continue

            if status == SyncStatus.REMOVED.value and remote_offer is not None:
                raise StreamRemoteConflictError(
                    f"Offer {local_offer.keitaro_offer_id} восстановлен в Keitaro; выполните Fetch"
                )

    def _apply_push_response(
        self,
        stream: Stream,
        remote_stream: KeitaroStream,
        report: PushReport,
    ) -> None:
        """Применить ответ Keitaro после PUT."""
        remote_by_id = {offer.offer_id: offer for offer in remote_stream.offers}
        for local_offer in stream.offers:
            remote_offer = remote_by_id.get(local_offer.keitaro_offer_id)
            if local_offer.is_archived:
                if remote_offer is not None:
                    local_offer.sync_status = SyncStatus.FAILED.value
                    report.issues.append(
                        self._issue_for_offer(
                            stream,
                            local_offer,
                            "Offer остался в Keitaro после удаления",
                            "remove_not_applied",
                        )
                    )
                else:
                    mark_offer_removed(local_offer)
                continue
            if remote_offer is None:
                local_offer.sync_status = SyncStatus.FAILED.value
                report.issues.append(
                    self._issue_for_offer(
                        stream,
                        local_offer,
                        "Offer отсутствует в ответе Keitaro",
                        "missing_in_response",
                    )
                )
                continue
            apply_remote_offer(local_offer, remote_offer)

        for remote_offer in remote_stream.offers:
            if any(offer.keitaro_offer_id == remote_offer.offer_id for offer in stream.offers):
                continue
            stream.offers.append(create_local_offer_from_remote(stream.id, remote_offer))

    def _apply_created_offers(
        self,
        stream: Stream,
        remote_stream: KeitaroStream,
        report: PushReport,
    ) -> None:
        """Применить Offers из ответа на создание потока."""
        remote_by_id = {offer.offer_id: offer for offer in remote_stream.offers}
        for local_offer in stream.offers:
            remote_offer = remote_by_id.get(local_offer.keitaro_offer_id)
            if remote_offer is None:
                if local_offer.is_archived:
                    mark_offer_removed(local_offer)
                else:
                    local_offer.sync_status = SyncStatus.FAILED.value
                    report.issues.append(
                        self._issue_for_offer(
                            stream,
                            local_offer,
                            "Offer отсутствует в ответе Keitaro",
                            "missing_in_response",
                        )
                    )
            else:
                apply_remote_offer(local_offer, remote_offer)

        for remote_offer in remote_stream.offers:
            if any(offer.keitaro_offer_id == remote_offer.offer_id for offer in stream.offers):
                continue
            stream.offers.append(create_local_offer_from_remote(stream.id, remote_offer))

    def _ensure_no_remote_weight_drift(
        self,
        local_offer: StreamOffer,
        remote_offer: KeitaroOfferStream,
    ) -> None:
        """Обнаружить внешнее изменение веса синхронизированного Offer."""
        if (
            local_offer.synced_weight is not None
            and remote_offer.share is not None
            and Decimal(remote_offer.share) != local_offer.synced_weight
        ):
            raise StreamRemoteConflictError(
                f"Вес Offer {local_offer.keitaro_offer_id} изменён в Keitaro; выполните Fetch"
            )

    @staticmethod
    def _needs_push(stream: Stream) -> bool:
        """Проверить, есть ли у потока изменения для отправки."""
        if stream.sync_status not in {
            SyncStatus.SYNCED.value,
            SyncStatus.REMOVED.value,
        }:
            return True
        return any(
            offer.sync_status not in {SyncStatus.SYNCED.value, SyncStatus.REMOVED.value}
            for offer in stream.offers
        )

    @staticmethod
    def _has_pending_changes(stream: Stream) -> bool:
        """Проверить наличие незавершённых изменений."""
        if stream.sync_status not in {
            SyncStatus.SYNCED.value,
            SyncStatus.REMOVED.value,
        }:
            return True
        return any(
            offer.sync_status not in {SyncStatus.SYNCED.value, SyncStatus.REMOVED.value}
            for offer in stream.offers
        )

    @staticmethod
    def _mark_pending_status(stream: Stream, status: SyncStatus) -> None:
        """Отметить незавершённые Offers результатом операции."""
        now = datetime.now(UTC)
        for offer in stream.offers:
            if offer.sync_status in {
                SyncStatus.SYNCED.value,
                SyncStatus.REMOVED.value,
            }:
                continue
            offer.sync_status = status.value
            offer.updated_at = now
        stream.sync_status = status.value
        stream.updated_at = now

    def _update_stream_status(self, stream: Stream) -> None:
        """Пересчитать состояние потока после ответа Keitaro."""
        statuses = {offer.sync_status for offer in stream.offers}
        if SyncStatus.UNKNOWN.value in statuses:
            stream.sync_status = SyncStatus.UNKNOWN.value
        elif SyncStatus.FAILED.value in statuses:
            stream.sync_status = SyncStatus.FAILED.value
        elif statuses <= {SyncStatus.SYNCED.value, SyncStatus.REMOVED.value}:
            stream.sync_status = SyncStatus.SYNCED.value
        else:
            stream.sync_status = SyncStatus.FAILED.value
        stream.updated_at = datetime.now(UTC)

    @staticmethod
    def _ensure_published(campaign: Campaign) -> None:
        """Проверить, что кампания опубликована в Keitaro."""
        if (
            campaign.publish_status != PublishStatus.PUBLISHED.value
            or campaign.keitaro_campaign_id is None
        ):
            raise CampaignStateConflictError(
                "Push доступен только для опубликованной кампании",
                publish_status=campaign.publish_status,
            )

    @staticmethod
    def _issue_for_stream(
        stream: Stream,
        message: str,
        code: str,
    ) -> PushIssue:
        """Создать ошибку уровня потока."""
        return PushIssue(
            message=message,
            code=code,
            stream_id=stream.id,
            stream_name=stream.name,
        )

    @staticmethod
    def _issue_for_offer(
        stream: Stream,
        offer: StreamOffer,
        message: str,
        code: str,
    ) -> PushIssue:
        """Создать ошибку уровня Offer."""
        return PushIssue(
            message=message,
            code=code,
            stream_id=stream.id,
            stream_name=stream.name,
            offer_link_id=offer.id,
            keitaro_offer_id=offer.keitaro_offer_id,
        )
