from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import run_scan
from src.config.settings import ConfigError, Settings
from src.models.contracts import ScanResult


def test_load_settings_applies_cli_overrides(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    regions = tmp_path / "regions.yaml"
    env_file.write_text("WINDOW_TITLE=From Env\nREGIONS_PATH=old.yaml\n", encoding="utf-8")
    regions.write_text(
        "\n".join(
            [
                "list_area:",
                "  bbox: [0, 0, 100, 100]",
                "chat_area:",
                "  bbox: [100, 0, 200, 100]",
                "card_area:",
                "  bbox: [100, 100, 200, 100]",
            ]
        ),
        encoding="utf-8",
    )
    args = SimpleNamespace(
        env_file=env_file,
        window_title="From CLI",
        regions_path=regions,
        database_url="sqlite:///:memory:",
        scroll_pages=2,
    )

    settings = run_scan.load_settings(args)

    assert settings.window_title == "From CLI"
    assert settings.regions_path == regions
    assert settings.database_url == "sqlite:///:memory:"
    assert settings.scroll_pages == 2


def test_validate_cli_settings_rejects_missing_window_title(tmp_path: Path) -> None:
    regions = tmp_path / "regions.yaml"
    regions.write_text("{}", encoding="utf-8")
    settings = Settings(window_title=None, regions_path=regions)

    with pytest.raises(ConfigError, match="WINDOW_TITLE"):
        run_scan.validate_cli_settings(settings)


def test_format_result_supports_plain_text_and_json() -> None:
    result = ScanResult(scan_id=3, total=4, succeeded=3, failed=1)

    plain = run_scan.format_result(result, as_json=False)
    json_text = run_scan.format_result(result, as_json=True)

    assert "scan_id: 3" in plain
    assert '"failed": 1' in json_text


def test_main_prints_result(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(run_scan, "load_settings", lambda args: object())
    monkeypatch.setattr(
        run_scan,
        "run_once",
        lambda settings, *, render_wait_ms: ScanResult(scan_id=1, total=2, succeeded=2, failed=0),
    )

    code = run_scan.main(["--json"])

    captured = capsys.readouterr()
    assert code == 0
    assert '"scan_id": 1' in captured.out


def test_main_reports_error(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(run_scan, "load_settings", lambda args: object())

    def fail(_settings, *, render_wait_ms: int) -> ScanResult:
        raise ConfigError("missing WINDOW_TITLE")

    monkeypatch.setattr(run_scan, "run_once", fail)

    code = run_scan.main([])

    captured = capsys.readouterr()
    assert code == 1
    assert "missing WINDOW_TITLE" in captured.err
