"""CLI entry point for running one unread-message scan."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai.client import LLMClient  # noqa: E402
from src.ai.extractor import CandidateExtractor  # noqa: E402
from src.ai.summarizer import ConversationSummarizer  # noqa: E402
from src.automation.actions import UIController  # noqa: E402
from src.capture.screenshot import ScreenCapturer  # noqa: E402
from src.capture.window import WindowLocator  # noqa: E402
from src.config.settings import ConfigError, Settings  # noqa: E402
from src.detector.badge_count import BadgeCounter  # noqa: E402
from src.detector.unread import UnreadDetector  # noqa: E402
from src.models.contracts import ScanResult  # noqa: E402
from src.ocr.reader import OCRReader  # noqa: E402
from src.orchestrator.runner import ScanOptions, ScanOrchestrator  # noqa: E402
from src.storage.db import ConversationRepository, Database, ScanRepository  # noqa: E402


@dataclass(frozen=True)
class Runtime:
    database: Database
    scans: ScanRepository
    conversations: ConversationRepository
    orchestrator: ScanOrchestrator


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one unread conversation scan.")
    parser.add_argument("--env-file", type=Path, default=Path(".env"), help="Environment file path.")
    parser.add_argument("--window-title", help="Target desktop window title override.")
    parser.add_argument("--regions-path", type=Path, help="regions.yaml path override.")
    parser.add_argument("--database-url", help="SQLAlchemy database URL override.")
    parser.add_argument("--scroll-pages", type=int, help="Chat history scroll pages override.")
    parser.add_argument("--render-wait-ms", type=int, default=300, help="Delay after each click.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    return parser.parse_args(argv)


def load_settings(args: argparse.Namespace) -> Settings:
    overrides: dict[str, Any] = {}
    if args.window_title:
        overrides["window_title"] = args.window_title
    if args.regions_path:
        overrides["regions_path"] = args.regions_path
    if args.database_url:
        overrides["database_url"] = args.database_url
    if args.scroll_pages is not None:
        overrides["scroll_pages"] = args.scroll_pages
    return Settings(_env_file=args.env_file, **overrides)


def validate_cli_settings(settings: Settings) -> None:
    """Validate settings needed for a desktop scan."""

    if not settings.window_title:
        raise ConfigError("missing required configuration: WINDOW_TITLE")
    if not settings.regions_path.exists():
        raise ConfigError(f"regions file does not exist: {settings.regions_path}")
    settings.load_regions()


def build_runtime(settings: Settings) -> Runtime:
    database = Database(settings.database_url)
    database.init()
    scans = ScanRepository(database)
    conversations = ConversationRepository(database)

    llm_client = None
    if settings.llm_api_key:
        llm_client = LLMClient(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
        )

    orchestrator = ScanOrchestrator(
        settings=settings,
        window_locator=WindowLocator(),
        capturer=ScreenCapturer(),
        detector=UnreadDetector(hsv_ranges=(settings.badge_color_hsv_range,)),
        badge_counter=BadgeCounter(),
        ui=UIController(),
        ocr=OCRReader(),
        summarizer=ConversationSummarizer(llm_client),
        extractor=CandidateExtractor(llm_client),
        scans=scans,
        conversations=conversations,
    )
    return Runtime(database=database, scans=scans, conversations=conversations, orchestrator=orchestrator)


def run_once(settings: Settings, *, render_wait_ms: int) -> ScanResult:
    validate_cli_settings(settings)
    runtime = build_runtime(settings)
    return runtime.orchestrator.run_scan(
        ScanOptions(scroll_pages=settings.scroll_pages, render_wait_ms=render_wait_ms)
    )


def format_result(result: ScanResult, *, as_json: bool) -> str:
    payload = result.model_dump()
    if as_json:
        return json.dumps(payload, ensure_ascii=False)
    return (
        "Scan complete\n"
        f"  scan_id: {payload['scan_id']}\n"
        f"  total: {payload['total']}\n"
        f"  succeeded: {payload['succeeded']}\n"
        f"  failed: {payload['failed']}"
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        settings = load_settings(args)
        result = run_once(settings, render_wait_ms=args.render_wait_ms)
    except Exception as exc:
        message = f"Scan failed: {exc}"
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        else:
            print(message, file=sys.stderr)
        return 1

    print(format_result(result, as_json=args.json))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
