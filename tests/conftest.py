"""Shared test data."""

from collections.abc import Callable
from typing import Any

import pytest

from repowatch.models import Repo


@pytest.fixture
def repo_json() -> Callable[..., dict[str, Any]]:
    """Return a factory for repository JSON as GitHub sends it, with overrides."""

    def make(**overrides: Any) -> dict[str, Any]:
        data = {
            "id": 699532645,
            "full_name": "astral-sh/uv",
            "description": "An extremely fast Python package manager.",
            "html_url": "https://github.com/astral-sh/uv",
            "language": "Rust",
            "topics": ["python", "packaging"],
            "fork": False,
            "archived": False,
            "stargazers_count": 1200,
            "forks_count": 80,
            "open_issues_count": 30,
            "subscribers_count": 50,
            "created_at": "2023-09-12T10:00:00Z",
            "pushed_at": "2026-12-17T08:30:00Z",
        }
        data.update(overrides)
        return data

    return make


@pytest.fixture
def make_repo(repo_json: Callable[..., dict[str, Any]]) -> Callable[..., Repo]:
    """Return a factory for Repo objects, with JSON field overrides."""

    def make(**overrides: Any) -> Repo:
        return Repo.from_api(repo_json(**overrides))

    return make
