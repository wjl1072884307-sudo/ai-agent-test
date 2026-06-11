from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "settings.example.yaml"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    llm_provider: str
    openai_api_key: str
    openai_model: str
    deepseek_api_key: str
    deepseek_model: str
    database_url: str
    follow_up_interval_hours: int


def load_settings(
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    env_path: str | Path | None = DEFAULT_ENV_PATH,
) -> Settings:
    config = _load_yaml(Path(config_path))

    if env_path is not None:
        load_dotenv(Path(env_path), override=False, encoding="utf-8-sig")

    provider = _env("LLM_PROVIDER", _get(config, "llm.provider", "mock")).lower()
    openai_key = _env("OPENAI_API_KEY", "")
    deepseek_key = _env("DEEPSEEK_API_KEY", "")
    provider = _resolve_provider(provider, openai_key, deepseek_key)

    return Settings(
        app_name=_env("APP_NAME", _get(config, "app.name", "AI Recruitment Agent")),
        app_env=_env("APP_ENV", _get(config, "app.env", "local")),
        llm_provider=provider,
        openai_api_key=openai_key,
        openai_model=_env("OPENAI_MODEL", _get(config, "llm.openai_model", "gpt-4o-mini")),
        deepseek_api_key=deepseek_key,
        deepseek_model=_env("DEEPSEEK_MODEL", _get(config, "llm.deepseek_model", "deepseek-chat")),
        database_url=_env("DATABASE_URL", _get(config, "database.url", "sqlite:///data/chat_automation.db")),
        follow_up_interval_hours=_env_int(
            "FOLLOW_UP_INTERVAL_HOURS",
            _get(config, "follow_up.interval_hours", 24),
        ),
    )


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}

    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _get(config: dict[str, Any], dotted_key: str, default: Any) -> Any:
    current: Any = config
    for key in dotted_key.split("."):
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def _env(key: str, default: Any) -> str:
    value = os.getenv(key)
    if value is None or value == "":
        return str(default)
    return value


def _env_int(key: str, default: Any) -> int:
    raw_value = _env(key, default)
    try:
        return int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{key} must be an integer, got {raw_value!r}") from exc


def _resolve_provider(provider: str, openai_key: str, deepseek_key: str) -> str:
    if provider == "openai" and not openai_key:
        return "mock"
    if provider == "deepseek" and not deepseek_key:
        return "mock"
    if provider not in {"mock", "openai", "deepseek"}:
        return "mock"
    return provider


settings = load_settings()
