"""Исключения взаимодействия с Keitaro Admin API."""

from __future__ import annotations


class KeitaroError(Exception):
    """Базовая ошибка взаимодействия с Keitaro.

    Атрибут ``unknown_outcome`` показывает, можно ли однозначно утверждать,
    что изменяющая операция не была выполнена на стороне Keitaro. Если он
    равен ``True``, бизнес-сервис должен проверить фактическое состояние
    объекта через GET-запрос и не повторять изменяющий запрос автоматически.
    """

    def __init__(self, message: str, *, unknown_outcome: bool = False) -> None:
        super().__init__(message)
        self.unknown_outcome = unknown_outcome


class KeitaroConfigurationError(KeitaroError):
    """Некорректная или неполная конфигурация клиента."""


class KeitaroTransportError(KeitaroError):
    """Сетевая ошибка при выполнении запроса к Keitaro."""

    def __init__(
        self,
        message: str,
        *,
        method: str,
        path: str,
        unknown_outcome: bool,
    ) -> None:
        super().__init__(message, unknown_outcome=unknown_outcome)
        self.method = method.upper()
        self.path = path


class KeitaroTimeoutError(KeitaroTransportError):
    """Таймаут запроса к Keitaro."""


class KeitaroHTTPError(KeitaroError):
    """Keitaro вернул HTTP-ответ с ошибочным статусом.

    Ответ получен, поэтому результат операции считается подтверждённым
    отказом Keitaro, а не неопределённым результатом.
    """

    def __init__(
        self,
        message: str,
        *,
        method: str,
        path: str,
        status_code: int,
        error_message: str | None = None,
    ) -> None:
        super().__init__(message, unknown_outcome=False)
        self.method = method.upper()
        self.path = path
        self.status_code = status_code
        self.error_message = error_message


class KeitaroResponseError(KeitaroError):
    """Ответ Keitaro не удалось разобрать или проверить по схеме."""

    def __init__(
        self,
        message: str,
        *,
        method: str,
        path: str,
        unknown_outcome: bool,
    ) -> None:
        super().__init__(message, unknown_outcome=unknown_outcome)
        self.method = method.upper()
        self.path = path
