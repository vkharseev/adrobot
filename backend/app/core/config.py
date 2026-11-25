"""Конфигурация Backend, загружаемая из переменных окружения."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    campaign_auto_publish: bool = False

    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://adrobot:adrobot@localhost:5433/adrobot"
    )

    keitaro_client: Literal["keitaro_client", "keitaro_client_local"] = "keitaro_client"
    keitaro_base_url: str | None = None
    keitaro_api_key: SecretStr | None = None
    keitaro_timeout: float = 30.0
    keitaro_local_demo_fetch: bool = False


@lru_cache
def get_settings() -> Settings:
    """Вернуть кэшированные настройки приложения."""
    return Settings()
