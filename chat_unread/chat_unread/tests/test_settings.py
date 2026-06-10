from pathlib import Path

import pytest

from src.config.settings import ConfigError, Settings


def _write_env(path: Path, regions_path: Path, *, include_key: bool = True) -> None:
    lines = [
        "WINDOW_TITLE=Test Chat Window",
        f"REGIONS_PATH={regions_path}",
        "LLM_MODEL=claude-test",
        "SCROLL_PAGES=2",
        "BADGE_COLOR_HSV_RANGE=[0,70,50,10,255,255]",
        "DATABASE_URL=sqlite:///tmp/test.db",
    ]
    if include_key:
        lines.insert(0, "LLM_API_KEY=test-api-key")
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_regions(path: Path) -> None:
    path.write_text(
        "\n".join(
            [
                "list_area:",
                "  bbox: [0, 0, 320, 900]",
                "chat_area:",
                "  bbox: [320, 0, 960, 900]",
                "card_area:",
                "  bbox: [360, 120, 880, 640]",
            ]
        ),
        encoding="utf-8",
    )


def test_settings_loads_env_and_regions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("WINDOW_TITLE", raising=False)

    regions_path = tmp_path / "regions.yaml"
    env_path = tmp_path / ".env"
    _write_regions(regions_path)
    _write_env(env_path, regions_path)

    settings = Settings(_env_file=env_path)
    settings.validate()
    regions = settings.load_regions()

    assert settings.llm_api_key == "test-api-key"
    assert settings.window_title == "Test Chat Window"
    assert settings.llm_model == "claude-test"
    assert settings.scroll_pages == 2
    assert settings.badge_color_hsv_range == (0, 70, 50, 10, 255, 255)
    assert settings.database_url == "sqlite:///tmp/test.db"
    assert regions.list_area.bbox == (0, 0, 320, 900)


def test_settings_missing_required_values_raise_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("WINDOW_TITLE", raising=False)

    regions_path = tmp_path / "regions.yaml"
    env_path = tmp_path / ".env"
    _write_regions(regions_path)
    _write_env(env_path, regions_path, include_key=False)

    settings = Settings(_env_file=env_path)

    with pytest.raises(ConfigError, match="LLM_API_KEY"):
        settings.validate()


def test_load_regions_invalid_format_raises_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("WINDOW_TITLE", raising=False)

    regions_path = tmp_path / "regions.yaml"
    env_path = tmp_path / ".env"
    regions_path.write_text(
        "\n".join(
            [
                "list_area:",
                "  bbox: [0, 0, 320]",
                "chat_area:",
                "  bbox: [320, 0, 960, 900]",
                "card_area:",
                "  bbox: [360, 120, 880, 640]",
            ]
        ),
        encoding="utf-8",
    )
    _write_env(env_path, regions_path)

    settings = Settings(_env_file=env_path)

    with pytest.raises(ConfigError, match="invalid regions configuration"):
        settings.load_regions()
