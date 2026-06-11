from pathlib import Path

from src.storage.db import init_db, list_tables, resolve_sqlite_path


EXPECTED_TABLES = {
    "candidates",
    "jobs",
    "job_agents",
    "conversations",
    "candidate_memory",
    "follow_up_tasks",
}


def test_init_db_creates_sqlite_file(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'chat_automation.db').as_posix()}"

    db_path = init_db(database_url)

    assert Path(db_path).exists()


def test_init_db_creates_expected_tables(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'chat_automation.db').as_posix()}"

    init_db(database_url)

    assert EXPECTED_TABLES.issubset(list_tables(database_url))


def test_init_db_is_idempotent(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'chat_automation.db').as_posix()}"

    first_path = init_db(database_url)
    second_path = init_db(database_url)

    assert first_path == second_path
    assert EXPECTED_TABLES.issubset(list_tables(database_url))


def test_relative_sqlite_url_resolves_from_base_dir(tmp_path):
    database_url = "sqlite:///data/test.db"

    resolved = resolve_sqlite_path(database_url, base_dir=tmp_path)

    assert resolved == str(tmp_path / "data" / "test.db")

