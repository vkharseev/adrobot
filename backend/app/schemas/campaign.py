"""Pydantic-схемы Campaign Creator."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    computed_field,
    field_validator,
)

from app.models.enums import CampaignState, PublishStatus
from app.schemas.stream import EditorStatus, StreamResponse

# Действующие коды ISO 3166-1 alpha-2 (актуальны на 2024-02-29).
ISO_COUNTRY_CODES = frozenset(
    """
    AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ
    BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS
    BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN
    CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE
    EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF
    GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM
    HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM
    JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC
    LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK
    ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA
    NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG
    PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW
    SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS
    ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO
    TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI
    VN VU WF WS YE YT ZA ZM ZW
    """.split()
)


def _validate_iso_country(value: str) -> str:
    """Проверить, что GEO-код входит в ISO 3166-1 alpha-2."""
    if value not in ISO_COUNTRY_CODES:
        raise ValueError("Код страны отсутствует в справочнике ISO 3166-1 alpha-2")
    return value


CampaignName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
]
GeoCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=2,
        max_length=2,
        pattern=r"^[A-Z]{2}$",
    ),
    AfterValidator(_validate_iso_country),
]
PositiveId = Annotated[StrictInt, Field(gt=0)]
OfferName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
]


class CampaignCreateRequest(BaseModel):
    """Запрос на локальное создание кампании со стартовыми потоками.

    ``keitaro_offer_name`` необязателен: он сохраняется для отображения
    Offer в локальной связи потока и не используется для запросов в Keitaro.
    """

    model_config = ConfigDict(extra="forbid")

    name: CampaignName
    geo_code: GeoCode
    keitaro_offer_id: PositiveId
    keitaro_offer_name: OfferName | None = None
    domain_id: PositiveId
    group_id: PositiveId
    traffic_source_id: PositiveId

    @field_validator("geo_code", mode="before")
    @classmethod
    def _normalize_geo_code(cls, value: object) -> object:
        """Привести GEO-код к верхнему регистру без пробелов."""
        if isinstance(value, str):
            return value.strip().upper()
        return value


class CampaignResponse(BaseModel):
    """Представление кампании в API Adrobot."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    keitaro_campaign_id: int | None
    name: str
    alias: str
    domain_id: int
    group_id: int
    traffic_source_id: int
    state: CampaignState
    publish_status: PublishStatus
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CampaignDetailsResponse(CampaignResponse):
    """Кампания с потоками и связанными офферами."""

    streams: list[StreamResponse] = Field(default_factory=list)


class CampaignEditorResponse(CampaignDetailsResponse):
    """Кампания с потоками, Offers и флагами Campaign Editor."""

    warnings: list[str] = Field(default_factory=list)

    @computed_field
    @property
    def has_pending_changes(self) -> bool:
        """Проверить наличие несинхронизированных изменений в кампании."""
        return any(stream.has_pending_changes for stream in self.streams)

    @computed_field
    @property
    def editor_status(self) -> EditorStatus:
        """Вернуть агрегированное состояние редактора кампании."""
        statuses = {stream.editor_status for stream in self.streams}
        if "unknown" in statuses:
            return "unknown"
        if "failed" in statuses:
            return "failed"
        if "pending" in statuses:
            return "pending"
        return "synced"

    @computed_field
    @property
    def can_fetch(self) -> bool:
        """Проверить, доступен ли Fetch из Keitaro."""
        return (
            self.publish_status == PublishStatus.PUBLISHED and self.keitaro_campaign_id is not None
        )

    @computed_field
    @property
    def can_push(self) -> bool:
        """Проверить, доступен ли Push накопленных изменений."""
        return self.can_fetch and self.has_pending_changes and self.editor_status != "unknown"

    @computed_field
    @property
    def can_cancel(self) -> bool:
        """Проверить, доступна ли отмена неопубликованных изменений."""
        return self.can_fetch and self.has_pending_changes and self.editor_status != "unknown"


class EditorActionError(BaseModel):
    """Ошибка обработки одного потока или Offer в действии редактора."""

    stream_id: UUID | None = None
    stream_name: str | None = None
    offer_link_id: UUID | None = None
    keitaro_offer_id: int | None = None
    message: str
    code: str


class EditorPushResponse(CampaignEditorResponse):
    """Результат Push to KT."""

    result: Literal["success", "partial", "failed", "no_changes"]
    errors: list[EditorActionError] = Field(default_factory=list)
