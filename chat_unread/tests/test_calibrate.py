from pathlib import Path

import pytest
import yaml

from scripts.calibrate import CalibrationError, build_regions_config, normalize_roi, save_regions
from src.config.settings import Settings


def _selections() -> dict[str, tuple[int, int, int, int]]:
    return {
        "list_area": (0, 0, 320, 900),
        "chat_area": (320, 0, 960, 900),
        "card_area": (360, 120, 880, 640),
    }


def test_build_regions_config_matches_regions_schema() -> None:
    data = build_regions_config(_selections())

    assert data["list_area"]["bbox"] == [0, 0, 320, 900]
    assert data["chat_area"]["description"]
    assert data["card_area"]["bbox"] == [360, 120, 880, 640]


def test_save_regions_writes_yaml_compatible_with_settings(tmp_path: Path) -> None:
    output = tmp_path / "regions.yaml"

    save_regions(output, _selections())

    raw = yaml.safe_load(output.read_text(encoding="utf-8"))
    assert raw["list_area"]["bbox"] == [0, 0, 320, 900]

    settings = Settings(regions_path=output)
    regions = settings.load_regions()

    assert regions.list_area.bbox == (0, 0, 320, 900)
    assert regions.chat_area.bbox == (320, 0, 960, 900)
    assert regions.card_area.bbox == (360, 120, 880, 640)


def test_normalize_roi_rejects_empty_selection() -> None:
    with pytest.raises(CalibrationError, match="positive"):
        normalize_roi((10, 20, 0, 30))


def test_build_regions_config_rejects_missing_region() -> None:
    selections = _selections()
    del selections["card_area"]

    with pytest.raises(CalibrationError, match="card_area"):
        build_regions_config(selections)
