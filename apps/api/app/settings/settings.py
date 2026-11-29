from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .application import AppSettings
from .constants import PROJECT_ROOT
from .database import DatabaseSettings
from .logging import LoggingSettings
from .media import MediaSettings


class Settings(BaseSettings):
    """Load settings from environment variables and the .env file."""

    model_config = SettingsConfigDict(
        env_prefix="ONDEKA_",
        env_nested_delimiter="__",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app: AppSettings = Field(default_factory=AppSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings."""
    return Settings()
