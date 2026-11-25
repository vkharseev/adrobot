"""Pydantic-модели внешних сущностей Keitaro Admin API.

Модели описывают только те поля, которые используются Adrobot. Ответы
Keitaro допускают дополнительные поля (``extra="allow"``), поскольку
фактические ответы API содержат данные, отсутствующие в OpenAPI-схеме.
Запросы, наоборот, запрещают неизвестные поля, чтобы не отправлять в
Keitaro неподтверждённые параметры.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

GroupType = Literal["campaigns", "offers", "landings", "domains"]
StreamType = Literal["forced", "regular", "default"]
StreamSchema = Literal["landings", "redirect", "action"]
FilterMode = Literal["accept", "reject"]
OfferState = Literal["active", "disabled"]
StreamState = Literal["active", "disabled", "deleted"]
OfferSelection = Literal["before_click", "after_click"]


class KeitaroResponseModel(BaseModel):
    """Базовая модель ответа Keitaro."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)


class KeitaroRequestModel(BaseModel):
    """Базовая модель запроса к Keitaro."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class KeitaroCampaign(KeitaroResponseModel):
    """Кампания Keitaro.

    ``domain_id`` отсутствует в схеме ответа предоставленной OpenAPI-
    спецификации, но подтверждён live-проверкой из KTR-01.
    """

    id: int
    name: str
    alias: str | None = None
    type: str | None = None
    state: str | None = None
    group_id: int | None = None
    traffic_source_id: int | None = None
    domain_id: int | None = None
    created_at: str | None = None
    updated_at: str | None = None


class KeitaroCampaignCreate(KeitaroRequestModel):
    """Данные для создания кампании Keitaro.

    Обязательные поля ``alias`` и ``name`` подтверждены схемой
    ``CampaignCreateRequired`` и официальной документацией Keitaro.
    """

    alias: str
    name: str
    domain_id: int | None = None
    group_id: str | None = None
    traffic_source_id: int | None = None

    @field_validator("group_id", mode="before")
    @classmethod
    def _normalize_group_id(cls, value: object) -> str | None:
        """Привести ID группы к строке, как требует схема запроса."""
        if value is None:
            return None
        return str(value)


class KeitaroFilterRequest(KeitaroRequestModel):
    """Фильтр потока в запросе Keitaro."""

    id: int | None = None
    name: str
    mode: FilterMode
    payload: list[str] = Field(default_factory=list)


class KeitaroFilter(KeitaroResponseModel):
    """Фильтр потока в ответе Keitaro.

    В спецификации ``payload`` описан строкой, однако live-проверка KTR-01
    подтвердила массив строк. Модель принимает оба варианта и нормализует
    значение к списку.
    """

    id: int | None = None
    stream_id: int | None = None
    name: str
    mode: str | None = None
    payload: list[str] = Field(default_factory=list)
    oid: str | None = None

    @field_validator("payload", mode="before")
    @classmethod
    def _normalize_payload(cls, value: object) -> object:
        """Привести строковый payload к массиву строк."""
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            return [str(item) for item in value]
        return value

    @field_validator("oid", mode="before")
    @classmethod
    def _normalize_oid(cls, value: object) -> object:
        """Привести числовой oid к строке.

        Спецификация описывает ``oid`` строкой, однако тестовый стенд
        возвращает его числом. Строки и ``None`` остаются без изменений.
        """
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
        return value


class KeitaroOfferStreamRequest(KeitaroRequestModel):
    """Связь Offer с потоком в запросе Keitaro."""

    offer_id: int
    share: int
    state: OfferState | None = None


class KeitaroOfferStream(KeitaroResponseModel):
    """Связь Offer с потоком в ответе Keitaro."""

    id: int | None = None
    stream_id: int | None = None
    offer_id: int
    state: str | None = None
    share: int | None = None
    created_at: str | None = None
    updated_at: str | None = None


class KeitaroStream(KeitaroResponseModel):
    """Поток (Flow) Keitaro."""

    id: int
    campaign_id: int | None = None
    type: str | None = None
    name: str
    position: int | None = None
    weight: float | None = None
    state: str | None = None
    stream_schema: str | None = Field(default=None, alias="schema")
    action_type: str | None = None
    action_payload: str | dict[str, Any] | None = None
    action_options: dict[str, Any] | None = None
    filters: list[KeitaroFilter] = Field(default_factory=list)
    offers: list[KeitaroOfferStream] = Field(default_factory=list)
    filter_or: bool | None = None
    collect_clicks: bool | None = None
    offer_selection: str | None = None
    comments: str | None = None
    updated_at: str | None = None


class KeitaroStreamCreate(KeitaroRequestModel):
    """Данные для создания потока Keitaro."""

    campaign_id: int
    type: StreamType
    name: str
    stream_schema: StreamSchema = Field(alias="schema")
    action_type: str
    action_payload: str | dict[str, Any] | None = None
    action_options: dict[str, Any] | None = None
    state: StreamState | None = None
    position: int | None = None
    weight: float | None = None
    filters: list[KeitaroFilterRequest] = Field(default_factory=list)
    offers: list[KeitaroOfferStreamRequest] = Field(default_factory=list)
    filter_or: bool | None = None
    collect_clicks: bool | None = None
    offer_selection: OfferSelection | None = None
    comments: str | None = None


class KeitaroStreamUpdate(KeitaroRequestModel):
    """Поля потока Keitaro, передаваемые при частичном обновлении.

    ``PUT /streams/{id}`` обновляет только переданные поля. Семантика
    массивов ``filters`` и ``offers`` требует отдельной проверки; клиент
    передаёт их ровно в том виде, в котором их сформировал вызывающий код.
    """

    campaign_id: int | None = None
    type: StreamType | None = None
    name: str | None = None
    stream_schema: StreamSchema | None = Field(default=None, alias="schema")
    action_type: str | None = None
    action_payload: str | dict[str, Any] | None = None
    action_options: dict[str, Any] | None = None
    state: StreamState | None = None
    position: int | None = None
    weight: float | None = None
    filters: list[KeitaroFilterRequest] | None = None
    offers: list[KeitaroOfferStreamRequest] | None = None
    filter_or: bool | None = None
    collect_clicks: bool | None = None
    offer_selection: OfferSelection | None = None
    comments: str | None = None


class KeitaroOffer(KeitaroResponseModel):
    """Глобальный Offer Keitaro."""

    id: int
    name: str
    group_id: int | None = None
    state: str | None = None
    action_type: str | None = None
    action_payload: str | dict[str, Any] | None = None
    affiliate_network_id: int | None = None
    country: list[str] = Field(default_factory=list)
    notes: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class KeitaroStreamType(KeitaroResponseModel):
    """Элемент справочника ``GET /stream_types``.

    Live-проверка KTR-01 подтвердила фактический формат ``{value, name}``
    вместо описанной в спецификации схемы ``StreamAction``.
    """

    value: str
    name: str | None = None


class KeitaroStreamSchema(KeitaroResponseModel):
    """Элемент справочника ``GET /stream_schemas``.

    Live-проверка KTR-01 подтвердила фактический формат
    ``{value, name, description}``.
    """

    value: str
    name: str | None = None
    description: str | None = None


class KeitaroStreamAction(KeitaroResponseModel):
    """Элемент справочника ``GET /streams_actions``."""

    key: str
    name: str | None = None
    field: str | None = None
    type: str | None = None
    description: str | None = None


class KeitaroStreamFilter(KeitaroResponseModel):
    """Элемент справочника ``GET /stream_filters``."""

    value: str
    tooltip: str | None = None
    modes: dict[str, str] = Field(default_factory=dict)
    group: str | None = None
    template: str | None = None
    header_template: str | None = None
    defaults: str | None = None


class KeitaroDomain(KeitaroResponseModel):
    """Домен Keitaro."""

    id: int
    name: str
    state: str | None = None
    group_id: int | None = None
    created_at: str | None = None
    updated_at: str | None = None


class KeitaroGroup(KeitaroResponseModel):
    """Группа Keitaro."""

    id: int
    name: str
    type: str | None = None
    position: int | None = None


class KeitaroTrafficSource(KeitaroResponseModel):
    """Источник трафика Keitaro (схема ``Source``)."""

    id: int
    name: str
    state: str | None = None
    postback_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
