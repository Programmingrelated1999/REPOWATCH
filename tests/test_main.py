import sqlite3
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import ClassVar

import pytest

from repowatch import main as main_module
from repowatch.errors import GitHubAPIError
from repowatch.main import main
from repowatch.models import Repo

MakeRepo = Callable[..., Repo]


class FakeClient:
    """Stands in for GitHubClient and records what was asked for.

    main() creates the client itself, so results and calls are kept on the class.
    The db_path fixture resets them before each test.
    """

    search_result: ClassVar[list[Repo]] = []
    repo_result: ClassVar[Repo | None] = None
    error: ClassVar[Exception | None] = None
    queries: ClassVar[list[str]] = []
    names: ClassVar[list[str]] = []

    def __init__(self, token: str) -> None:
        self.token = token

    def search_repos(self, query: str) -> list[Repo]:
        FakeClient.queries.append(query)
        if FakeClient.error:
            raise FakeClient.error
        return FakeClient.search_result

    def fetch_repo(self, full_name: str) -> Repo:
        FakeClient.names.append(full_name)
        if FakeClient.error:
            raise FakeClient.error
        assert FakeClient.repo_result is not None
        return FakeClient.repo_result


@pytest.fixture
def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Set up a fake GitHub client, a test token and a temporary database."""
    path = tmp_path / "data" / "repowatch.db"
    monkeypatch.setenv("REPOWATCH_DB_PATH", str(path))
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    # Never read the real .env file in tests.
    monkeypatch.setattr(main_module, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(main_module, "GitHubClient", FakeClient)
    FakeClient.search_result = []
    FakeClient.repo_result = None
    FakeClient.error = None
    FakeClient.queries = []
    FakeClient.names = []
    return path


def _stored_ids(path: Path) -> list[int]:
    with sqlite3.connect(path) as conn:
        return [row[0] for row in conn.execute("SELECT id FROM repos ORDER BY id")]


def test_collect_uses_default_query_and_saves(
    db_path: Path, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeClient.search_result = [make_repo(id=1), make_repo(id=2)]

    assert main(["collect"]) == 0

    since = date.today() - timedelta(days=90)
    assert FakeClient.queries == [f"created:>={since.isoformat()} stars:>=50"]
    assert _stored_ids(db_path) == [1, 2]
    assert capsys.readouterr().out == "Saved 2 repos (2 new, 0 updated).\n"


def test_collect_with_query(db_path: Path, make_repo: MakeRepo) -> None:
    FakeClient.search_result = [make_repo()]

    assert main(["collect", "--query", "topic:llm stars:>=50"]) == 0

    assert FakeClient.queries == ["topic:llm stars:>=50"]


def test_collect_twice_reports_updates(
    db_path: Path, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeClient.search_result = [make_repo(id=1)]
    main(["collect"])
    FakeClient.search_result = [make_repo(id=1), make_repo(id=2)]

    main(["collect"])

    assert capsys.readouterr().out.splitlines()[-1] == (
        "Saved 2 repos (1 new, 1 updated)."
    )


def test_add_saves_one_repo(
    db_path: Path, make_repo: MakeRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeClient.repo_result = make_repo()

    assert main(["add", "astral-sh/uv"]) == 0

    assert FakeClient.names == ["astral-sh/uv"]
    assert _stored_ids(db_path) == [699532645]
    assert capsys.readouterr().out == "Saved 1 repo (1 new, 0 updated).\n"


def test_collect_after_add_keeps_subscribers_count(
    db_path: Path, make_repo: MakeRepo
) -> None:
    FakeClient.repo_result = make_repo(subscribers_count=50)
    main(["add", "astral-sh/uv"])
    FakeClient.search_result = [make_repo(subscribers_count=None)]

    assert main(["collect"]) == 0

    with sqlite3.connect(db_path) as conn:
        [(count,)] = conn.execute("SELECT subscribers_count FROM repos").fetchall()
    assert count == 50


def test_add_rejects_bad_repo_name(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["add", "not-a-repo"])

    assert exit_info.value.code == 2
    assert "owner/name" in capsys.readouterr().err
    assert FakeClient.names == []


def test_missing_command_is_a_usage_error(db_path: Path) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])

    assert exit_info.value.code == 2


def test_empty_search_saves_nothing(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["collect"]) == 0

    assert (
        capsys.readouterr().out == "No repos matched the search. Nothing was saved.\n"
    )
    assert not db_path.exists()


def test_github_error_exits_1_without_traceback(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeClient.error = GitHubAPIError("GitHub returned 404 for /repos/a/b: Not Found.")

    assert main(["add", "a/b"]) == 1

    output = capsys.readouterr()
    assert output.err == "Error: GitHub returned 404 for /repos/a/b: Not Found.\n"
    assert "Traceback" not in output.err
    assert not db_path.exists()


def test_missing_token_exits_1(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GITHUB_TOKEN")

    assert main(["collect"]) == 1

    assert "GITHUB_TOKEN is missing" in capsys.readouterr().err


def test_database_error_exits_1(
    db_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    make_repo: MakeRepo,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("REPOWATCH_DB_PATH", str(tmp_path))  # A folder, not a file.
    FakeClient.search_result = [make_repo()]

    assert main(["collect"]) == 1

    assert "Could not open the database" in capsys.readouterr().err
