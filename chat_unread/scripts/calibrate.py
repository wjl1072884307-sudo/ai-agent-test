"""Interactive screen-region calibration helper.

Usage:
    python scripts/calibrate.py --image path/to/screenshot.png --output config/regions.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable

import cv2
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import Regions  # noqa: E402

REGION_STEPS = (
    ("list_area", "Chat session list area used by detector."),
    ("chat_area", "Active conversation message area used by OCR."),
    ("card_area", "Candidate/message card area used by extractor."),
)


class CalibrationError(Exception):
    """Raised when calibration cannot produce a valid regions file."""


def normalize_roi(roi: Iterable[int | float]) -> tuple[int, int, int, int]:
    """Convert an OpenCV ROI into a validated bbox tuple."""

    values = tuple(int(round(value)) for value in roi)
    if len(values) != 4:
        raise CalibrationError("ROI must contain x, y, width, height")

    x, y, width, height = values
    if x < 0 or y < 0:
        raise CalibrationError("ROI x/y must be non-negative")
    if width <= 0 or height <= 0:
        raise CalibrationError("ROI width/height must be positive")
    return x, y, width, height


def build_regions_config(selections: dict[str, tuple[int, int, int, int]]) -> dict:
    """Build and validate a regions.yaml-compatible mapping."""

    data = {}
    descriptions = dict(REGION_STEPS)
    for name, _description in REGION_STEPS:
        if name not in selections:
            raise CalibrationError(f"missing region selection: {name}")
        data[name] = {
            "description": descriptions[name],
            "bbox": list(normalize_roi(selections[name])),
        }

    Regions.model_validate(data)
    return data


def save_regions(path: Path, selections: dict[str, tuple[int, int, int, int]]) -> None:
    """Save selected regions to YAML after schema validation."""

    data = build_regions_config(selections)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


def load_image(path: Path):
    """Load a screenshot image for calibration."""

    image = cv2.imread(str(path))
    if image is None:
        raise CalibrationError(f"failed to load image: {path}")
    return image


def select_regions(image) -> dict[str, tuple[int, int, int, int]]:
    """Interactively select all required screen regions."""

    selections: dict[str, tuple[int, int, int, int]] = {}
    preview = image.copy()

    for name, _description in REGION_STEPS:
        window_title = f"Select {name} - press Enter/Space to confirm, Esc to cancel"
        roi = cv2.selectROI(window_title, preview, showCrosshair=True, fromCenter=False)
        cv2.destroyWindow(window_title)

        bbox = normalize_roi(roi)
        selections[name] = bbox
        x, y, width, height = bbox
        cv2.rectangle(preview, (x, y), (x + width, y + height), (0, 255, 0), 2)
        cv2.putText(
            preview,
            name,
            (x, max(20, y - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

    cv2.destroyAllWindows()
    return selections


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Calibrate list/chat/card screen regions.")
    parser.add_argument("--image", required=True, type=Path, help="Screenshot image to annotate.")
    parser.add_argument(
        "--output",
        default=Path("config/regions.yaml"),
        type=Path,
        help="regions.yaml output path.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        image = load_image(args.image)
        selections = select_regions(image)
        save_regions(args.output, selections)
    except CalibrationError as exc:
        print(f"Calibration failed: {exc}", file=sys.stderr)
        return 1

    print(f"Saved regions to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
