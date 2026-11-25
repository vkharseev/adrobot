"""Клиент Keitaro Admin API.

Клиент инкапсулирует HTTP-взаимодействие с Keitaro: формирование URL,
авторизацию через заголовок ``Api-Key``, таймауты, разбор JSON, обработку
ошибок и логирование. Бизнес-логика Adrobot в клиенте отсутствует.
"""

from __future__ import annotations

import logging
import time
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.clients.keitaro_errors import (
    KeitaroConfigurationError,
    KeitaroHTTPError,
    KeitaroResponseError,
    KeitaroTimeoutError,
    KeitaroTransportError,
)
from app.clients.keitaro_protocol import KeitaroClientProtocol
from app.clients.keitaro_schemas import (
    GroupType,
    KeitaroCampaign,
    KeitaroCampaignCreate,
    KeitaroDomain,
    KeitaroGroup,
    KeitaroOffer,
    KeitaroStream,
    KeitaroStreamAction,
    KeitaroStreamCreate,
    KeitaroStreamFilter,
    KeitaroStreamSchema,
    KeitaroStreamType,
    KeitaroStreamUpdate,
    KeitaroTrafficSource,
)
from app.core.config import Settings

logger = logging.getLogger(__name__)

ADMIN_API_PREFIX = "/admin_api/v1"
SUCCESS_STATUS_CODES = frozenset({200, 201})
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

ModelT = TypeVar("ModelT", bound=BaseModel)
ListModelT = TypeVar("ListModelT", bound=BaseModel)


def _is_write_method(method: str) -> bool:
    """Проверить, может ли метод изменять данные в Keitaro."""
    return method.upper() in WRITE_METHODS


def normalize_base_url(base_url: str) -> str:
    """Привести адрес Keitaro к базовому URL Admin API.

    Допускается передать адрес трекера (``https://tracker.example``) или
    полный адрес Admin API (``https://tracker.example/admin_api/v1``).
    """
    value = base_url.strip().rstrip("/")
    if not value:
        raise KeitaroConfigurationError("KEITARO_BASE_URL не задан")

    try:
        url = httpx.URL(value)
    except httpx.InvalidURL as exc:
        raise KeitaroConfigurationError("KEITARO_BASE_URL содержит некорректный URL") from exc

    if url.scheme not in {"http", "https"} or not url.host:
        raise KeitaroConfigurationError(
            "KEITARO_BASE_URL должен содержать http(s)-адрес трекера Keitaro"
        )
    if url.query or url.fragment:
        raise KeitaroConfigurationError(
            "KEITARO_BASE_URL не должен содержать query-параметры или fragment"
        )

    if not value.endswith(ADMIN_API_PREFIX):
        value = f"{value}{ADMIN_API_PREFIX}"
    return f"{value}/"


def create_keitaro_client(
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> KeitaroClientProtocol | None:
    """Создать клиент Keitaro, если конфигурация задана.

    ``KEITARO_CLIENT=keitaro_client_local`` включает локальный in-memory
    имитатор Keitaro и не требует URL и API Key. По умолчанию используется
    реальный HTTP-клиент.

    Если ни URL, ни API Key не заданы, возвращается ``None``: приложение
    может работать без Keitaro на этапах локальной разработки. Если задан
    только один из параметров, это считается ошибкой конфигурации.
    """
    if settings.keitaro_client == "keitaro_client_local":
        from app.clients.keitaro_client_local import KeitaroClientLocal

        logger.warning(
            "KEITARO_CLIENT=keitaro_client_local: используется локальный "
            "имитатор Keitaro, реальные запросы к API не выполняются"
        )
        return KeitaroClientLocal(
            demo_fetch=settings.keitaro_local_demo_fetch,
        )

    base_url = (settings.keitaro_base_url or "").strip()
    api_key = (
        settings.keitaro_api_key.get_secret_value().strip()
        if settings.keitaro_api_key is not None
        else ""
    )

    if not base_url and not api_key:
        return None
    if not base_url:
        raise KeitaroConfigurationError("KEITARO_BASE_URL не задан")
    if not api_key:
        raise KeitaroConfigurationError("KEITARO_API_KEY не задан")

    return KeitaroClient(
        base_url=base_url,
        api_key=api_key,
        timeout=settings.keitaro_timeout,
        transport=transport,
    )


class KeitaroClient:
    """Асинхронный клиент Keitaro Admin API."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Создать клиент и HTTPX-клиент с переиспользованием соединений."""
        normalized_base_url = normalize_base_url(base_url)
        normalized_api_key = api_key.strip()

        if not normalized_api_key:
            raise KeitaroConfigurationError("KEITARO_API_KEY не задан")
        if timeout <= 0:
            raise KeitaroConfigurationError("Таймаут запросов к Keitaro должен быть больше нуля")

        self._base_url = normalized_base_url
        self._timeout = timeout
        self._http = httpx.AsyncClient(
            base_url=normalized_base_url,
            headers={
                "Api-Key": normalized_api_key,
                "Accept": "application/json",
            },
            timeout=httpx.Timeout(timeout),
            transport=transport,
        )

    @property
    def base_url(self) -> str:
        """Вернуть нормализованный базовый URL Admin API."""
        return self._base_url

    @property
    def timeout(self) -> float:
        """Вернуть настроенный таймаут запросов в секундах."""
        return self._timeout

    @property
    def is_closed(self) -> bool:
        """Проверить, закрыт ли HTTP-клиент."""
        return self._http.is_closed

    async def aclose(self) -> None:
        """Закрыть HTTP-клиент и освободить соединения."""
        await self._http.aclose()

    async def get_campaigns(
        self,
        *,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[KeitaroCampaign]:
        """Получить список кампаний Keitaro."""
        return await self._get_list(
            "/campaigns",
            KeitaroCampaign,
            params={"offset": offset, "limit": limit},
        )

    async def get_campaign(self, campaign_id: int) -> KeitaroCampaign:
        """Получить кампанию Keitaro по ID."""
        return await self._get_model(f"/campaigns/{campaign_id}", KeitaroCampaign)

    async def create_campaign(self, payload: KeitaroCampaignCreate) -> KeitaroCampaign:
        """Создать кампанию в Keitaro."""
        path = "/campaigns"
        data = await self._request("POST", path, payload=payload)
        return self._validate_model(KeitaroCampaign, data, method="POST", path=path)

    async def get_campaign_streams(
        self,
        campaign_id: int,
        *,
        demo_fetch: bool = False,
    ) -> list[KeitaroStream]:
        """Получить потоки кампании Keitaro.

        ``demo_fetch`` игнорируется: параметр существует для совместимости
        с тестовым локальным клиентом.
        """
        return await self._get_list(
            f"/campaigns/{campaign_id}/streams",
            KeitaroStream,
        )

    async def get_stream(self, stream_id: int) -> KeitaroStream:
        """Получить поток Keitaro по ID."""
        return await self._get_model(f"/streams/{stream_id}", KeitaroStream)

    async def create_stream(self, payload: KeitaroStreamCreate) -> KeitaroStream:
        """Создать поток в Keitaro."""
        path = "/streams"
        data = await self._request("POST", path, payload=payload)
        return self._validate_model(KeitaroStream, data, method="POST", path=path)

    async def update_stream(
        self,
        stream_id: int,
        payload: KeitaroStreamUpdate,
    ) -> KeitaroStream:
        """Обновить поток Keitaro.

        Клиент передаёт только явно заданные поля. Семантику массивов
        ``filters`` и ``offers`` определяет вызывающий сервис: для
        подтверждённой работы с составом офферов нужен read-modify-write.
        """
        path = f"/streams/{stream_id}"
        data = await self._request("PUT", path, payload=payload)
        return self._validate_model(KeitaroStream, data, method="PUT", path=path)

    async def delete_stream(self, stream_id: int) -> KeitaroStream:
        """Переместить поток Keitaro в архив."""
        path = f"/streams/{stream_id}"
        data = await self._request("DELETE", path)
        return self._validate_model(KeitaroStream, data, method="DELETE", path=path)

    async def restore_stream(self, stream_id: int) -> KeitaroStream:
        """Восстановить поток Keitaro из архива."""
        path = f"/streams/{stream_id}/restore"
        data = await self._request("POST", path)
        return self._validate_model(KeitaroStream, data, method="POST", path=path)

    async def get_stream_types(self) -> list[KeitaroStreamType]:
        """Получить справочник типов потоков Keitaro."""
        return await self._get_list("/stream_types", KeitaroStreamType)

    async def get_stream_schemas(self) -> list[KeitaroStreamSchema]:
        """Получить справочник схем потоков Keitaro."""
        return await self._get_list("/stream_schemas", KeitaroStreamSchema)

    async def get_stream_filters(self) -> list[KeitaroStreamFilter]:
        """Получить справочник доступных фильтров потоков Keitaro."""
        return await self._get_list("/stream_filters", KeitaroStreamFilter)

    async def get_streams_actions(self) -> list[KeitaroStreamAction]:
        """Получить справочник доступных действий потоков Keitaro."""
        return await self._get_list("/streams_actions", KeitaroStreamAction)

    async def get_offers(self) -> list[KeitaroOffer]:
        """Получить глобальный список Offers Keitaro."""
        return await self._get_list("/offers", KeitaroOffer)

    async def get_offer(self, offer_id: int) -> KeitaroOffer:
        """Получить глобальный Offer Keitaro по ID."""
        return await self._get_model(f"/offers/{offer_id}", KeitaroOffer)

    async def get_domains(self) -> list[KeitaroDomain]:
        """Получить список доменов Keitaro."""
        return await self._get_list("/domains", KeitaroDomain)

    async def get_groups(
        self,
        group_type: GroupType = "campaigns",
    ) -> list[KeitaroGroup]:
        """Получить список групп Keitaro указанного типа."""
        return await self._get_list(
            "/groups",
            KeitaroGroup,
            params={"type": group_type},
        )

    async def get_traffic_sources(self) -> list[KeitaroTrafficSource]:
        """Получить список источников трафика Keitaro."""
        return await self._get_list("/traffic_sources", KeitaroTrafficSource)

    async def _get_model(
        self,
        path: str,
        model: type[ModelT],
        *,
        params: dict[str, Any] | None = None,
    ) -> ModelT:
        """Выполнить GET и проверить ответ по модели."""
        data = await self._request("GET", path, params=params)
        return self._validate_model(model, data, method="GET", path=path)

    async def _get_list(
        self,
        path: str,
        model: type[ListModelT],
        *,
        params: dict[str, Any] | None = None,
    ) -> list[ListModelT]:
        """Выполнить GET и проверить список ответов по модели."""
        data = await self._request("GET", path, params=params)
        return self._validate_list(model, data, method="GET", path=path)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: BaseModel | None = None,
    ) -> Any:
        """Выполнить HTTP-запрос и вернуть разобранный JSON."""
        request_method = method.upper()
        request_params = {key: value for key, value in (params or {}).items() if value is not None}
        request_json = (
            payload.model_dump(mode="json", by_alias=True, exclude_unset=True)
            if payload is not None
            else None
        )

        started_at = time.perf_counter()
        try:
            response = await self._http.request(
                request_method,
                path,
                params=request_params or None,
                json=request_json,
            )
        except httpx.TimeoutException as exc:
            self._log_transport_error(request_method, path, exc)
            raise KeitaroTimeoutError(
                f"Таймаут запроса к Keitaro: {request_method} {path}",
                method=request_method,
                path=path,
                unknown_outcome=_is_write_method(request_method),
            ) from exc
        except httpx.TransportError as exc:
            self._log_transport_error(request_method, path, exc)
            raise KeitaroTransportError(
                f"Ошибка соединения с Keitaro: {request_method} {path}",
                method=request_method,
                path=path,
                unknown_outcome=_is_write_method(request_method),
            ) from exc

        duration_ms = (time.perf_counter() - started_at) * 1000

        if response.status_code not in SUCCESS_STATUS_CODES:
            error_message = self._extract_error_message(response)
            logger.warning(
                "Keitaro API %s %s -> HTTP %s за %.1f мс: %s",
                request_method,
                path,
                response.status_code,
                duration_ms,
                error_message or "описание отсутствует",
            )
            raise KeitaroHTTPError(
                self._format_http_error(
                    request_method,
                    path,
                    response.status_code,
                    error_message,
                ),
                method=request_method,
                path=path,
                status_code=response.status_code,
                error_message=error_message,
            )

        logger.info(
            "Keitaro API %s %s -> HTTP %s за %.1f мс",
            request_method,
            path,
            response.status_code,
            duration_ms,
        )

        try:
            return response.json()
        except ValueError as exc:
            logger.error(
                "Некорректный JSON в ответе Keitaro %s %s",
                request_method,
                path,
            )
            raise KeitaroResponseError(
                f"Keitaro вернул некорректный JSON: {request_method} {path}",
                method=request_method,
                path=path,
                unknown_outcome=_is_write_method(request_method),
            ) from exc

    def _validate_model(
        self,
        model: type[ModelT],
        data: Any,
        *,
        method: str,
        path: str,
    ) -> ModelT:
        """Проверить ответ по Pydantic-модели."""
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            logger.error(
                "Ответ Keitaro не соответствует схеме %s %s: %s",
                method,
                path,
                model.__name__,
            )
            raise KeitaroResponseError(
                f"Keitaro вернул ответ, не соответствующий схеме: {method} {path}",
                method=method,
                path=path,
                unknown_outcome=_is_write_method(method),
            ) from exc

    def _validate_list(
        self,
        model: type[ListModelT],
        data: Any,
        *,
        method: str,
        path: str,
    ) -> list[ListModelT]:
        """Проверить список ответов по Pydantic-модели."""
        adapter = TypeAdapter(list[model])  # type: ignore[valid-type]
        try:
            return adapter.validate_python(data)
        except ValidationError as exc:
            logger.error(
                "Список ответов Keitaro не соответствует схеме %s %s: %s",
                method,
                path,
                model.__name__,
            )
            raise KeitaroResponseError(
                f"Keitaro вернул ответ, не соответствующий схеме: {method} {path}",
                method=method,
                path=path,
                unknown_outcome=_is_write_method(method),
            ) from exc

    @staticmethod
    def _log_transport_error(
        method: str,
        path: str,
        exc: httpx.TransportError,
    ) -> None:
        """Записать ошибку соединения без заголовков и тел запросов."""
        logger.error(
            "Ошибка запроса к Keitaro %s %s: %s: %s",
            method,
            path,
            type(exc).__name__,
            exc,
        )

    @staticmethod
    def _extract_error_message(response: httpx.Response) -> str | None:
        """Извлечь безопасное описание ошибки из тела ответа Keitaro."""
        try:
            data = response.json()
        except ValueError:
            return None

        if not isinstance(data, dict):
            return None

        error = data.get("error")
        if isinstance(error, str) and error.strip():
            return error.strip()[:500]

        field_names = [str(key) for key in data]
        if field_names:
            return f"Некорректные поля: {', '.join(field_names[:10])}"
        return None

    @staticmethod
    def _format_http_error(
        method: str,
        path: str,
        status_code: int,
        error_message: str | None,
    ) -> str:
        """Сформировать текст исключения HTTP-ошибки."""
        message = f"Keitaro API вернул HTTP {status_code}: {method} {path}"
        if error_message:
            return f"{message} — {error_message}"
        return message
