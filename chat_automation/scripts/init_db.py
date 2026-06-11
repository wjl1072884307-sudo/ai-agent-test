from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import settings  # noqa: E402
from src.storage.db import init_db  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize the SQLite database.")
    parser.add_argument(
        "--database-url",
        default=settings.database_url,
        help="SQLite database URL. Defaults to DATABASE_URL from settings.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    db_path = init_db(args.database_url)
    print(f"Initialized database: {db_path}")


if __name__ == "__main__":
    main()

