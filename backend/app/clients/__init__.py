"""Клиенты внешних систем."""

from app.clients.keitaro_client import KeitaroClient, create_keitaro_client
from app.clients.keitaro_client_local import KeitaroClientLocal
from app.clients.keitaro_errors import (
    KeitaroConfigurationError,
    KeitaroError,
    KeitaroHTTPError,
    KeitaroResponseError,
    KeitaroTimeoutError,
    KeitaroTransportError,
)
from app.clients.keitaro_protocol import KeitaroClientProtocol

__all__ = [
    "KeitaroClient",
    "KeitaroClientLocal",
    "KeitaroClientProtocol",
    "KeitaroConfigurationError",
    "KeitaroError",
    "KeitaroHTTPError",
    "KeitaroResponseError",
    "KeitaroTimeoutError",
    "KeitaroTransportError",
    "create_keitaro_client",
]
