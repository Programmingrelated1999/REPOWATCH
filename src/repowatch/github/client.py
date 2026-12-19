"""Requests to the GitHub REST API."""

import re
from datetime import UTC, datetime
from typing import Any

import requests

from repowatch.config import (
    API_BASE_URL,
    API_VERSION,
    SEARCH_PAGE_SIZE,
    TIMEOUT_SECONDS,
)
from repowatch.errors import GitHubAPIError
from repowatch.models import Repo

# owner/name, e.g. astral-sh/uv. Rejects anything that could change the URL path.
_REPO_NAME_PATTERN = re.compile(r"[A-Za-z0-9-]+/(?!\.\.?$)[A-Za-z0-9._-]+")


def is_valid_repo_name(full_name: str) -> bool:
    """Return whether a string has the owner/name form of a GitHub repository."""
    return _REPO_NAME_PATTERN.fullmatch(full_name) is not None


class GitHubClient:
    """Fetches repositories from the GitHub REST API."""

    def __init__(self, token: str) -> None:
        self._headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": "repowatch",
        }

    def fetch_repo(self, full_name: str) -> Repo:
        """Return one repository by its owner/name, e.g. astral-sh/uv."""
        if not is_valid_repo_name(full_name):
            raise ValueError(f"Not a repository name in owner/name form: {full_name!r}")
        return Repo.from_api(self._get(f"/repos/{full_name}"))

    def search_repos(self, query: str) -> list[Repo]:
        """Return up to 100 repositories matching a search query, most stars first."""
        data = self._get(
            "/search/repositories",
            params={
                "q": query,
                "sort": "stars",
                "order": "desc",
                "per_page": SEARCH_PAGE_SIZE,
            },
        )
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise GitHubAPIError("GitHub's search response has no 'items' list")
        return [Repo.from_api(item) for item in items]

    def _get(self, path: str, params: dict[str, str | int] | None = None) -> Any:
        """Send one GET request to GitHub and return the JSON response."""
        try:
            response = requests.get(
                f"{API_BASE_URL}{path}",
                headers=self._headers,
                params=params,
                timeout=TIMEOUT_SECONDS,
            )
        except requests.RequestException as e:
            raise GitHubAPIError(f"Could not reach GitHub for {path}: {e}") from e

        if not response.ok:
            raise GitHubAPIError(
                f"GitHub returned {response.status_code} for {path}: "
                f"{_error_message(response)}.{_rate_limit_hint(response)}"
            )
        try:
            return response.json()
        except requests.JSONDecodeError as e:
            raise GitHubAPIError(f"GitHub returned invalid JSON for {path}") from e


def _rate_limit_hint(response: requests.Response) -> str:
    """Return when to try again if the response is a rate limit, else ''."""
    if response.status_code not in (403, 429):
        return ""
    retry_after = response.headers.get("retry-after", "")
    if retry_after.isdigit():
        return f" Rate limited: try again in {retry_after} seconds."
    reset = response.headers.get("x-ratelimit-reset", "")
    if response.headers.get("x-ratelimit-remaining") == "0" and reset.isdigit():
        reset_time = datetime.fromtimestamp(int(reset), tz=UTC).astimezone()
        return f" Rate limited: try again after {reset_time:%H:%M:%S}."
    if response.status_code == 429 or "rate limit" in response.text.lower():
        return " Rate limited: wait at least one minute."
    return ""


def _error_message(response: requests.Response) -> str:
    """Return GitHub's explanation for a failed request."""
    try:
        body = response.json()
    except requests.JSONDecodeError:
        return response.reason or "No details given"
    if not isinstance(body, dict):
        return str(body)
    message = str(body.get("message", "No details given"))
    return f"{message} {body['errors']}" if body.get("errors") else message
