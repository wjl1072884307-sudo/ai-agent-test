"""Application settings and screen region loading."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigError(Exception):
    """Raised when application configuration is missing or invalid."""


class Region(BaseModel):
    """Named screen area configured as x, y, width, height."""

    bbox: tuple[int, int, int, int]
    description: str | None = None

    @field_validator("bbox", mode="before")
    @classmethod
    def _validate_bbox(cls, value: Any) -> Any:
        if not isinstance(value, (list, tuple)):
            raise ValueError("bbox must be a list or tuple of four integers")
        if len(value) != 4:
            raise ValueError("bbox must contain exactly four values: x, y, width, height")
        return value

    @field_validator("bbox")
    @classmethod
    def _validate_bbox_values(
        cls, value: tuple[int, int, int, int]
    ) -> tuple[int, int, int, int]:
        x, y, width, height = value
        if x < 0 or y < 0:
            raise ValueError("bbox x/y must be non-negative")
        if width <= 0 or height <= 0:
            raise ValueError("bbox width/height must be positive")
        return value


class Regions(BaseModel):
    """All configured screen areas required by the agent."""

    list_area: Region
    chat_area: Region
    card_area: Region

    @model_validator(mode="before")
    @classmethod
    def _allow_plain_bbox_values(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        normalized = dict(value)
        for key in ("list_area", "chat_area", "card_area"):
            area = normalized.get(key)
            if isinstance(area, (list, tuple)):
                normalized[key] = {"bbox": area}
        return normalized


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or an env file."""

    window_title: str | None = None
    llm_api_key: str | None = None
    llm_base_url: str = "https://api.anthropic.com"
    llm_model: str = "claude-3-5-sonnet-latest"
    regions_path: Path = Path("config/regions.yaml")
    scroll_pages: int = 3
    badge_color_hsv_range: tuple[int, int, int, int, int, int] = Field(
        default=(0, 70, 50, 10, 255, 255)
    )
    log_level: str = "INFO"
    database_url: str = "sqlite:///data/chat_unread.db"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("badge_color_hsv_range", mode="before")
    @classmethod
    def _parse_hsv_range(cls, value: Any) -> Any:
        if isinstance(value, str):
            raw_value = value.strip()
            if raw_value.startswith("["):
                value = json.loads(raw_value)
                return value

            parts = [part.strip() for part in raw_value.split(",") if part.strip()]
            if len(parts) != 6:
                raise ValueError("badge_color_hsv_range must contain six integers")
            return tuple(int(part) for part in parts)
        return value

    @field_validator("scroll_pages")
    @classmethod
    def _validate_scroll_pages(cls, value: int) -> int:
        if value < 1:
            raise ValueError("scroll_pages must be at least 1")
        return value

    def validate(self) -> None:
        """Validate startup-critical settings."""

        missing = []
        if not self.llm_api_key:
            missing.append("LLM_API_KEY")
        if not self.window_title:
            missing.append("WINDOW_TITLE")

        if missing:
            joined = ", ".join(missing)
            raise ConfigError(f"missing required configuration: {joined}")

        if not self.regions_path.exists():
            raise ConfigError(f"regions file does not exist: {self.regions_path}")

        self.load_regions()

    def load_regions(self) -> Regions:
        """Load and validate screen regions from regions_path."""

        try:
            with self.regions_path.open("r", encoding="utf-8") as file:
                raw = yaml.safe_load(file)
        except FileNotFoundError as exc:
            raise ConfigError(f"regions file does not exist: {self.regions_path}") from exc
        except OSError as exc:
            raise ConfigError(f"failed to read regions file: {self.regions_path}") from exc
        except yaml.YAMLError as exc:
            raise ConfigError(f"invalid regions yaml: {self.regions_path}") from exc

        if not isinstance(raw, dict):
            raise ConfigError("regions yaml must contain a mapping")

        data = raw.get("regions", raw)
        try:
            return Regions.model_validate(data)
        except ValidationError as exc:
            raise ConfigError(f"invalid regions configuration: {exc}") from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance."""

    return Settings()
