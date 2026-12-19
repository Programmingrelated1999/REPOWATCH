"""The local SQLite database that stores repositories."""

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from repowatch.errors import DatabaseError
from repowatch.models import Repo

# Stored in SQLite's user_version, so a later change can detect older databases.
SCHEMA_VERSION = 1

_CREATE_REPOS_TABLE = """
CREATE TABLE IF NOT EXISTS repos (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    description TEXT,
    html_url TEXT NOT NULL,
    language TEXT,
    topics TEXT NOT NULL,
    is_fork INTEGER NOT NULL,
    is_archived INTEGER NOT NULL,
    stars_count INTEGER NOT NULL,
    forks_count INTEGER NOT NULL,
    open_issues_count INTEGER NOT NULL,
    subscribers_count INTEGER,
    created_at TEXT NOT NULL,
    pushed_at TEXT,
    first_registered_at TEXT NOT NULL,
    last_fetched_at TEXT NOT NULL
)
"""

# Not unique: a renamed repo's old name can be taken by a new repo.
_CREATE_FULL_NAME_INDEX = (
    "CREATE INDEX IF NOT EXISTS repos_full_name ON repos (full_name)"
)

# Every column except first_registered_at is replaced with GitHub's latest values.
# Search results have no subscribers_count, so a missing value keeps the stored one.
_UPSERT_REPO = """
INSERT INTO repos (
    id, full_name, description, html_url, language, topics, is_fork, is_archived,
    stars_count, forks_count, open_issues_count, subscribers_count, created_at,
    pushed_at, first_registered_at, last_fetched_at
) VALUES (
    :id, :full_name, :description, :html_url, :language, :topics, :is_fork,
    :is_archived, :stars_count, :forks_count, :open_issues_count,
    :subscribers_count, :created_at, :pushed_at, :fetched_at, :fetched_at
)
ON CONFLICT (id) DO UPDATE SET
    full_name = excluded.full_name,
    description = excluded.description,
    html_url = excluded.html_url,
    language = excluded.language,
    topics = excluded.topics,
    is_fork = excluded.is_fork,
    is_archived = excluded.is_archived,
    stars_count = excluded.stars_count,
    forks_count = excluded.forks_count,
    open_issues_count = excluded.open_issues_count,
    subscribers_count = COALESCE(excluded.subscribers_count, repos.subscribers_count),
    created_at = excluded.created_at,
    pushed_at = excluded.pushed_at,
    last_fetched_at = excluded.last_fetched_at
"""


@dataclass(frozen=True)
class SaveResult:
    """How many saved repos were new and how many already existed."""

    new: int
    updated: int


def connect(path: Path) -> sqlite3.Connection:
    """Open the database at path, creating its folder if needed."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # autocommit=False: every change runs in a transaction until commit.
        return sqlite3.connect(path, autocommit=False)
    except (OSError, sqlite3.Error) as e:
        raise DatabaseError(f"Could not open the database at {path}: {e}") from e


def create_tables(conn: sqlite3.Connection) -> None:
    """Create the tables if the database is new, and check its schema version."""
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version != 0:
            raise DatabaseError(
                f"The database has schema version {version}, "
                f"but this RepoWatch expects version {SCHEMA_VERSION}."
            )
        with conn:
            conn.execute(_CREATE_REPOS_TABLE)
            conn.execute(_CREATE_FULL_NAME_INDEX)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    except sqlite3.Error as e:
        raise DatabaseError(f"Could not create the database tables: {e}") from e


def save_repos(
    conn: sqlite3.Connection, repos: list[Repo], fetched_at: datetime
) -> SaveResult:
    """Insert or update repos in one transaction; store nothing if any fails."""
    rows = [_to_row(repo, fetched_at) for repo in repos]
    new = 0
    try:
        with conn:
            for row in rows:
                existing = conn.execute(
                    "SELECT 1 FROM repos WHERE id = ?", (row["id"],)
                ).fetchone()
                conn.execute(_UPSERT_REPO, row)
                if existing is None:
                    new += 1
    except sqlite3.Error as e:
        raise DatabaseError(f"Could not save repos, so none were saved: {e}") from e
    return SaveResult(new=new, updated=len(rows) - new)


def _to_row(repo: Repo, fetched_at: datetime) -> dict[str, Any]:
    """Return the column values for one repo."""
    return {
        "id": repo.id,
        "full_name": repo.full_name,
        "description": repo.description,
        "html_url": repo.html_url,
        "language": repo.language,
        "topics": json.dumps(repo.topics),
        "is_fork": int(repo.is_fork),
        "is_archived": int(repo.is_archived),
        "stars_count": repo.stars_count,
        "forks_count": repo.forks_count,
        "open_issues_count": repo.open_issues_count,
        "subscribers_count": repo.subscribers_count,
        "created_at": _format_time(repo.created_at),
        "pushed_at": _format_time(repo.pushed_at) if repo.pushed_at else None,
        "fetched_at": _format_time(fetched_at),
    }


def _format_time(value: datetime) -> str:
    """Format a datetime as ISO 8601 in UTC, to the second, e.g. 2026-12-18T09:00:00Z."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
