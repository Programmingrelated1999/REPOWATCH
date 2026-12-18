"""The repowatch command line: collect repos from GitHub into the local database."""

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from repowatch.config import (
    DEFAULT_MIN_STARS,
    DEFAULT_SEARCH_DAYS,
    get_db_path,
    get_github_token,
)
from repowatch.db import SaveResult, connect, create_tables, save_repos
from repowatch.errors import RepoWatchError
from repowatch.github.client import GitHubClient, is_valid_repo_name
from repowatch.models import Repo


def main(argv: list[str] | None = None) -> int:
    """Run a repowatch command and return its exit code."""
    args = _build_parser().parse_args(argv)
    try:
        load_dotenv(find_dotenv(usecwd=True))
        client = GitHubClient(get_github_token())
        repos = _fetch_repos(client, args)
        if not repos:
            print("No repos matched the search. Nothing was saved.")
            return 0
        result = _store_repos(repos, get_db_path())
    except RepoWatchError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    total = result.new + result.updated
    print(
        f"Saved {total} repo{'' if total == 1 else 's'} "
        f"({result.new} new, {result.updated} updated)."
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    """Return the parser for the collect and add commands."""
    parser = argparse.ArgumentParser(
        prog="repowatch",
        description="Collect GitHub repositories into a local database.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    collect = commands.add_parser(
        "collect", help="Save up to 100 repos from a GitHub search, most stars first."
    )
    collect.add_argument(
        "--query",
        help=(
            "GitHub search query, e.g. 'topic:llm stars:>=50'. Default: repos "
            f"created in the last {DEFAULT_SEARCH_DAYS} days with at least "
            f"{DEFAULT_MIN_STARS} stars."
        ),
    )

    add = commands.add_parser("add", help="Save one repo by name.")
    add.add_argument("repo", type=_repo_name, help="owner/name, e.g. astral-sh/uv")
    return parser


def _repo_name(value: str) -> str:
    """Check a repo name given on the command line."""
    if not is_valid_repo_name(value):
        raise argparse.ArgumentTypeError(
            f"{value!r} is not a repository name in owner/name form, e.g. astral-sh/uv"
        )
    return value


def _default_query(today: date) -> str:
    """Return the default search: recently created repos with some stars."""
    created_since = today - timedelta(days=DEFAULT_SEARCH_DAYS)
    return f"created:>={created_since.isoformat()} stars:>={DEFAULT_MIN_STARS}"


def _fetch_repos(client: GitHubClient, args: argparse.Namespace) -> list[Repo]:
    """Fetch the repos the chosen command asks for."""
    if args.command == "add":
        return [client.fetch_repo(args.repo)]
    return client.search_repos(args.query or _default_query(date.today()))


def _store_repos(repos: list[Repo], db_path: Path) -> SaveResult:
    """Save repos to the database in one transaction."""
    conn = connect(db_path)
    try:
        create_tables(conn)
        return save_repos(conn, repos, fetched_at=datetime.now(UTC))
    finally:
        conn.close()
