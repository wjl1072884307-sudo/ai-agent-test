"""Application settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigError(Exception):
    """Raised when application configuration is missing or invalid."""


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or an env file."""

    llm_api_key: str | None = None
    llm_base_url: str = "https://api.anthropic.com"
    llm_model: str = "claude-3-5-sonnet-latest"
    log_level: str = "INFO"
    database_url: str = "sqlite:///data/chat_unread.db"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    def validate(self) -> None:
        """Validate startup-critical settings."""

        if not self.database_url:
            raise ConfigError("missing required configuration: DATABASE_URL")
