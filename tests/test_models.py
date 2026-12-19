from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from repowatch.errors import GitHubAPIError
from repowatch.models import Repo

RepoJson = Callable[..., dict[str, Any]]


def test_from_api_maps_all_fields(repo_json: RepoJson) -> None:
    repo = Repo.from_api(repo_json())

    assert repo == Repo(
        id=699532645,
        full_name="astral-sh/uv",
        description="An extremely fast Python package manager.",
        html_url="https://github.com/astral-sh/uv",
        language="Rust",
        topics=["python", "packaging"],
        is_fork=False,
        is_archived=False,
        stars_count=1200,
        forks_count=80,
        open_issues_count=30,
        subscribers_count=50,
        created_at=datetime(2023, 9, 12, 10, 0, tzinfo=UTC),
        pushed_at=datetime(2026, 12, 17, 8, 30, tzinfo=UTC),
    )


def test_from_api_search_result_has_no_subscribers_count(repo_json: RepoJson) -> None:
    data = repo_json()
    del data["subscribers_count"]

    assert Repo.from_api(data).subscribers_count is None


def test_from_api_accepts_null_optional_fields(repo_json: RepoJson) -> None:
    repo = Repo.from_api(repo_json(description=None, language=None, pushed_at=None))

    assert repo.description is None
    assert repo.language is None
    assert repo.pushed_at is None


def test_from_api_missing_required_field_raises(repo_json: RepoJson) -> None:
    data = repo_json()
    del data["stargazers_count"]

    with pytest.raises(GitHubAPIError, match="stargazers_count"):
        Repo.from_api(data)


def test_from_api_converts_offset_timestamp_to_utc(repo_json: RepoJson) -> None:
    repo = Repo.from_api(repo_json(created_at="2023-09-12T12:00:00+02:00"))

    assert repo.created_at == datetime(2023, 9, 12, 10, 0, tzinfo=UTC)
    assert repo.created_at.tzinfo is UTC


@pytest.mark.parametrize("field", ["created_at", "pushed_at"])
def test_from_api_timestamp_without_time_zone_raises(
    repo_json: RepoJson, field: str
) -> None:
    with pytest.raises(GitHubAPIError, match="no time zone"):
        Repo.from_api(repo_json(**{field: "2023-09-12T10:00:00"}))


def test_from_api_bad_timestamp_raises(repo_json: RepoJson) -> None:
    with pytest.raises(GitHubAPIError, match="unexpected format"):
        Repo.from_api(repo_json(created_at="not a date"))
