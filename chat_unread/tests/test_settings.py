from pathlib import Path

import pytest

from src.config.settings import ConfigError, Settings


def _write_env(path: Path, *, include_key: bool = True) -> None:
    lines = [
        "LLM_MODEL=claude-test",
        "DATABASE_URL=sqlite:///tmp/test.db",
    ]
    if include_key:
        lines.insert(0, "LLM_API_KEY=test-api-key")
    path.write_text("\n".join(lines), encoding="utf-8")


def test_settings_loads_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    env_path = tmp_path / ".env"
    _write_env(env_path)

    settings = Settings(_env_file=env_path)
    settings.validate()

    assert settings.llm_api_key == "test-api-key"
    assert settings.llm_model == "claude-test"
    assert settings.database_url == "sqlite:///tmp/test.db"


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    settings = Settings(_env_file="nonexistent.env")

    assert settings.llm_base_url == "https://api.anthropic.com"
    assert settings.log_level == "INFO"
    assert settings.database_url.endswith("chat_unread.db")


def test_validate_missing_database_url_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file="nonexistent.env")
    settings.database_url = ""

    with pytest.raises(ConfigError, match="DATABASE_URL"):
        settings.validate()
