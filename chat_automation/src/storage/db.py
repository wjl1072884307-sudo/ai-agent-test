from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from src.config import PROJECT_ROOT, settings


SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def resolve_sqlite_path(
    database_url: str = settings.database_url,
    base_dir: str | Path = PROJECT_ROOT,
) -> str:
    if database_url in {":memory:", "sqlite:///:memory:"}:
        return ":memory:"

    if database_url.startswith("sqlite:///"):
        raw_path = database_url.removeprefix("sqlite:///")
    elif "://" in database_url:
        raise ValueError(f"Only sqlite database URLs are supported: {database_url}")
    else:
        raw_path = database_url

    db_path = Path(raw_path)
    if not db_path.is_absolute():
        db_path = Path(base_dir) / db_path

    return str(db_path)


def connect(
    database_url: str = settings.database_url,
    base_dir: str | Path = PROJECT_ROOT,
) -> sqlite3.Connection:
    db_path = resolve_sqlite_path(database_url, base_dir=base_dir)

    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(
    database_url: str = settings.database_url,
    schema_path: str | Path = SCHEMA_PATH,
    base_dir: str | Path = PROJECT_ROOT,
) -> str:
    db_path = resolve_sqlite_path(database_url, base_dir=base_dir)
    schema_sql = Path(schema_path).read_text(encoding="utf-8")

    with connect(database_url, base_dir=base_dir) as connection:
        connection.executescript(schema_sql)

    return db_path


def list_tables(
    database_url: str = settings.database_url,
    base_dir: str | Path = PROJECT_ROOT,
) -> set[str]:
    with connect(database_url, base_dir=base_dir) as connection:
        rows: Iterable[sqlite3.Row] = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
            """
        )
        return {row["name"] for row in rows}

