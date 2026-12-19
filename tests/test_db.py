import json
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from repowatch.db import (
    SCHEMA_VERSION,
    SaveResult,
    connect,
    create_tables,
    save_repos,
)
from repowatch.errors import DatabaseError
from repowatch.models import Repo

MakeRepo = Callable[..., Repo]
FIRST_RUN = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
SECOND_RUN = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = connect(tmp_path / "repowatch.db")
    create_tables(connection)
    yield connection
    connection.close()


def _rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    cursor = conn.execute("SELECT * FROM repos ORDER BY id")
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def test_connect_creates_missing_folder(tmp_path: Path) -> None:
    path = tmp_path / "data" / "nested" / "repowatch.db"

    connect(path).close()

    assert path.exists()


def test_connect_failure_raises(tmp_path: Path) -> None:
    with pytest.raises(DatabaseError, match="Could not open"):
        connect(tmp_path)  # A folder, not a database file.


def test_create_tables_sets_schema_version_and_is_repeatable(
    conn: sqlite3.Connection,
) -> None:
    create_tables(conn)

    assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert _rows(conn) == []


def test_create_tables_rejects_unknown_schema_version(tmp_path: Path) -> None:
    connection = connect(tmp_path / "repowatch.db")
    connection.execute("PRAGMA user_version = 99")
    connection.commit()

    with pytest.raises(DatabaseError, match="schema version 99"):
        create_tables(connection)
    connection.close()


def test_save_new_repo_stores_all_columns(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    result = save_repos(conn, [make_repo(subscribers_count=None)], FIRST_RUN)

    assert result == SaveResult(new=1, updated=0)
    assert _rows(conn) == [
        {
            "id": 699532645,
            "full_name": "astral-sh/uv",
            "description": "An extremely fast Python package manager.",
            "html_url": "https://github.com/astral-sh/uv",
            "language": "Rust",
            "topics": json.dumps(["python", "packaging"]),
            "is_fork": 0,
            "is_archived": 0,
            "stars_count": 1200,
            "forks_count": 80,
            "open_issues_count": 30,
            "subscribers_count": None,
            "created_at": "2023-09-12T10:00:00Z",
            "pushed_at": "2026-12-17T08:30:00Z",
            "first_registered_at": "2026-12-15T09:00:00Z",
            "last_fetched_at": "2026-12-15T09:00:00Z",
        }
    ]


def test_saving_again_updates_the_same_row(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    save_repos(conn, [make_repo()], FIRST_RUN)

    result = save_repos(conn, [make_repo(stargazers_count=1450)], SECOND_RUN)

    assert result == SaveResult(new=0, updated=1)
    [row] = _rows(conn)
    assert row["stars_count"] == 1450
    assert row["last_fetched_at"] == "2026-12-18T09:00:00Z"
    assert row["first_registered_at"] == "2026-12-15T09:00:00Z"


def test_missing_subscribers_count_keeps_stored_value(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    save_repos(conn, [make_repo(subscribers_count=50)], FIRST_RUN)

    # A search result has no subscribers_count.
    save_repos(conn, [make_repo(subscribers_count=None)], SECOND_RUN)

    [row] = _rows(conn)
    assert row["subscribers_count"] == 50
    assert row["last_fetched_at"] == "2026-12-18T09:00:00Z"


def test_new_subscribers_count_replaces_stored_value(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    save_repos(conn, [make_repo(subscribers_count=50)], FIRST_RUN)

    save_repos(conn, [make_repo(subscribers_count=0)], SECOND_RUN)

    [row] = _rows(conn)
    assert row["subscribers_count"] == 0


def test_renamed_repo_updates_full_name_in_same_row(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    save_repos(conn, [make_repo(full_name="old-owner/uv")], FIRST_RUN)

    save_repos(conn, [make_repo(full_name="astral-sh/uv")], SECOND_RUN)

    assert [row["full_name"] for row in _rows(conn)] == ["astral-sh/uv"]


def test_two_repos_can_share_a_full_name(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    repos = [make_repo(id=1, full_name="a/b"), make_repo(id=2, full_name="a/b")]

    result = save_repos(conn, repos, FIRST_RUN)

    assert result == SaveResult(new=2, updated=0)
    assert [row["id"] for row in _rows(conn)] == [1, 2]


def test_mix_of_new_and_existing_repos_is_counted(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    save_repos(conn, [make_repo(id=1)], FIRST_RUN)

    result = save_repos(conn, [make_repo(id=1), make_repo(id=2)], SECOND_RUN)

    assert result == SaveResult(new=1, updated=1)


def test_failure_partway_stores_nothing(
    conn: sqlite3.Connection, make_repo: MakeRepo
) -> None:
    save_repos(conn, [make_repo(id=1, stargazers_count=10)], FIRST_RUN)
    # full_name is NOT NULL, so the second repo makes the insert fail.
    broken = replace(make_repo(id=3), full_name=None)
    repos = [make_repo(id=1, stargazers_count=20), make_repo(id=2), broken]

    with pytest.raises(DatabaseError, match="none were saved"):
        save_repos(conn, repos, SECOND_RUN)

    [row] = _rows(conn)
    assert row["id"] == 1
    assert row["stars_count"] == 10
    assert row["last_fetched_at"] == "2026-12-15T09:00:00Z"


def test_save_empty_list(conn: sqlite3.Connection) -> None:
    assert save_repos(conn, [], FIRST_RUN) == SaveResult(new=0, updated=0)
