from pathlib import Path

import pytest

from src.config import load_settings


CONFIG_ENV_KEYS = [
    "APP_NAME",
    "APP_ENV",
    "LLM_PROVIDER",
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_MODEL",
    "DATABASE_URL",
    "FOLLOW_UP_INTERVAL_HOURS",
]


def write_config(path: Path) -> None:
    path.write_text(
        """
app:
  name: Test Agent
  env: test
llm:
  provider: mock
  openai_model: yaml-openai
  deepseek_model: yaml-deepseek
database:
  url: sqlite:///yaml.db
follow_up:
  interval_hours: 12
""".strip(),
        encoding="utf-8",
    )


def clear_config_env(monkeypatch):
    for key in CONFIG_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_loads_defaults_from_yaml(tmp_path, monkeypatch):
    config_path = tmp_path / "settings.yaml"
    write_config(config_path)
    clear_config_env(monkeypatch)

    settings = load_settings(config_path=config_path, env_path=None)

    assert settings.app_name == "Test Agent"
    assert settings.app_env == "test"
    assert settings.llm_provider == "mock"
    assert settings.database_url == "sqlite:///yaml.db"
    assert settings.openai_model == "yaml-openai"
    assert settings.deepseek_model == "yaml-deepseek"
    assert settings.follow_up_interval_hours == 12


def test_environment_overrides_yaml(tmp_path, monkeypatch):
    config_path = tmp_path / "settings.yaml"
    write_config(config_path)
    clear_config_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setenv("OPENAI_MODEL", "env-openai")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///env.db")
    monkeypatch.setenv("FOLLOW_UP_INTERVAL_HOURS", "36")

    settings = load_settings(config_path=config_path, env_path=None)

    assert settings.llm_provider == "openai"
    assert settings.openai_api_key == "test-openai-key"
    assert settings.openai_model == "env-openai"
    assert settings.database_url == "sqlite:///env.db"
    assert settings.follow_up_interval_hours == 36


def test_provider_falls_back_to_mock_without_api_key(tmp_path, monkeypatch):
    config_path = tmp_path / "settings.yaml"
    write_config(config_path)
    clear_config_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")

    settings = load_settings(config_path=config_path, env_path=None)

    assert settings.llm_provider == "mock"


def test_invalid_follow_up_interval_raises(tmp_path, monkeypatch):
    config_path = tmp_path / "settings.yaml"
    write_config(config_path)
    clear_config_env(monkeypatch)
    monkeypatch.setenv("FOLLOW_UP_INTERVAL_HOURS", "soon")

    with pytest.raises(ValueError, match="FOLLOW_UP_INTERVAL_HOURS"):
        load_settings(config_path=config_path, env_path=None)
