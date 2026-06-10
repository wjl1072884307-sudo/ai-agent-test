"""CLI: import a chat screenshot image into storage as one conversation.

Usage:
    python scripts/import_image.py path/to/screenshot.png
    python scripts/import_image.py shot.png --database-url sqlite:///data/demo.db --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai.client import LLMClient  # noqa: E402
from src.ai.extractor import CandidateExtractor  # noqa: E402
from src.ai.summarizer import ConversationSummarizer  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.ocr.reader import OCRReader  # noqa: E402
from src.orchestrator.image_import import ImageImporter  # noqa: E402
from src.storage.db import ConversationRepository, Database, ScanRepository  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Import a chat screenshot as one conversation.")
    p.add_argument("image", type=Path, help="Path to the screenshot image.")
    p.add_argument("--env-file", type=Path, default=Path(".env"))
    p.add_argument("--database-url", help="SQLAlchemy database URL override.")
    p.add_argument("--label", help="Contact label override.")
    p.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    return p.parse_args(argv)


def build_importer(settings: Settings) -> ImageImporter:
    database = Database(settings.database_url)
    database.init()
    llm_client = None
    if settings.llm_api_key:
        llm_client = LLMClient(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
        )
    return ImageImporter(
        ocr=OCRReader(),
        summarizer=ConversationSummarizer(llm_client),
        extractor=CandidateExtractor(llm_client),
        scans=ScanRepository(database),
        conversations=ConversationRepository(database),
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    overrides = {}
    if args.database_url:
        overrides["database_url"] = args.database_url
    settings = Settings(_env_file=args.env_file, **overrides)

    try:
        importer = build_importer(settings)
        result = importer.import_image(args.image, label=args.label)
    except Exception as exc:  # noqa: BLE001
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        else:
            print(f"Import failed: {exc}", file=sys.stderr)
        return 1

    payload = result.model_dump()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        status = "成功" if result.succeeded else "失败"
        print(f"导入{status}  scan_id={result.scan_id}  total={result.total} "
              f"succeeded={result.succeeded} failed={result.failed}")
    return 0 if result.succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
