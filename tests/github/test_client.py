import json
from collections.abc import Callable
from typing import Any

import pytest
import requests

from repowatch.config import API_VERSION, TIMEOUT_SECONDS
from repowatch.errors import GitHubAPIError
from repowatch.github import client as client_module
from repowatch.github.client import GitHubClient, is_valid_repo_name

RepoJson = Callable[..., dict[str, Any]]
TOKEN = "secret-test-token"


class FakeGet:
    """Stands in for requests.get: records calls and returns or raises a result."""

    def __init__(self, result: requests.Response | Exception) -> None:
        self.result = result
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, url: str, **kwargs: Any) -> requests.Response:
        self.calls.append((url, kwargs))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _response(
    status: int = 200,
    body: Any = None,
    raw: bytes | None = None,
    headers: dict[str, str] | None = None,
    reason: str = "OK",
) -> requests.Response:
    """Build a real Response object without a network call."""
    response = requests.Response()
    response.status_code = status
    response.reason = reason
    response._content = raw if raw is not None else json.dumps(body).encode()
    response.encoding = "utf-8"
    response.headers.update(headers or {})
    return response


def _install(monkeypatch: pytest.MonkeyPatch, result: Any) -> FakeGet:
    fake = FakeGet(result)
    monkeypatch.setattr(client_module.requests, "get", fake)
    return fake


def test_fetch_repo_sends_request_and_returns_repo(
    monkeypatch: pytest.MonkeyPatch, repo_json: RepoJson
) -> None:
    fake = _install(monkeypatch, _response(body=repo_json()))

    repo = GitHubClient(TOKEN).fetch_repo("astral-sh/uv")

    assert repo.id == 699532645
    [(url, kwargs)] = fake.calls
    assert url == "https://api.github.com/repos/astral-sh/uv"
    assert kwargs["timeout"] == TIMEOUT_SECONDS
    assert kwargs["params"] is None
    assert kwargs["headers"] == {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {TOKEN}",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": "repowatch",
    }


def test_search_repos_sends_query_and_returns_repos(
    monkeypatch: pytest.MonkeyPatch, repo_json: RepoJson
) -> None:
    body = {
        "total_count": 2,
        "incomplete_results": False,
        "items": [repo_json(), repo_json(id=1, full_name="a/b")],
    }
    fake = _install(monkeypatch, _response(body=body))

    repos = GitHubClient(TOKEN).search_repos("topic:llm stars:>=50")

    assert [repo.full_name for repo in repos] == ["astral-sh/uv", "a/b"]
    [(url, kwargs)] = fake.calls
    assert url == "https://api.github.com/search/repositories"
    assert kwargs["params"] == {
        "q": "topic:llm stars:>=50",
        "sort": "stars",
        "order": "desc",
        "per_page": 100,
    }
    assert kwargs["timeout"] == TIMEOUT_SECONDS


def test_search_repos_empty_result(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _response(body={"total_count": 0, "items": []}))

    assert GitHubClient(TOKEN).search_repos("nothing") == []


def test_search_repos_without_items_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _response(body={"message": "odd"}))

    with pytest.raises(GitHubAPIError, match="items"):
        GitHubClient(TOKEN).search_repos("q")


@pytest.mark.parametrize("items", [None, 5, "text", {"id": 1}])
def test_search_repos_items_not_a_list_raises(
    monkeypatch: pytest.MonkeyPatch, items: Any
) -> None:
    _install(monkeypatch, _response(body={"items": items}))

    with pytest.raises(GitHubAPIError, match="items"):
        GitHubClient(TOKEN).search_repos("q")


def test_search_repos_response_not_an_object_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(monkeypatch, _response(body=[1, 2]))

    with pytest.raises(GitHubAPIError, match="items"):
        GitHubClient(TOKEN).search_repos("q")


@pytest.mark.parametrize("item", [5, None, "text", [1]])
def test_search_repos_item_not_an_object_raises(
    monkeypatch: pytest.MonkeyPatch, item: Any
) -> None:
    _install(monkeypatch, _response(body={"items": [item]}))

    with pytest.raises(GitHubAPIError, match="unexpected format"):
        GitHubClient(TOKEN).search_repos("q")


def test_http_error_includes_github_message(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(
        monkeypatch,
        _response(404, body={"message": "Not Found"}, reason="Not Found"),
    )

    with pytest.raises(GitHubAPIError) as error:
        GitHubClient(TOKEN).fetch_repo("missing/repo")

    assert str(error.value) == "GitHub returned 404 for /repos/missing/repo: Not Found."


def test_http_error_includes_validation_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = {"message": "Validation Failed", "errors": [{"code": "invalid"}]}
    _install(monkeypatch, _response(422, body=body))

    with pytest.raises(GitHubAPIError, match="Validation Failed .*invalid"):
        GitHubClient(TOKEN).search_repos("bad:")


def test_http_error_without_json_uses_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _response(502, raw=b"<html>", reason="Bad Gateway"))

    with pytest.raises(GitHubAPIError, match="502 .*Bad Gateway"):
        GitHubClient(TOKEN).search_repos("q")


def test_rate_limit_with_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(
        monkeypatch,
        _response(429, body={"message": "Too many"}, headers={"retry-after": "30"}),
    )

    with pytest.raises(GitHubAPIError, match="try again in 30 seconds"):
        GitHubClient(TOKEN).search_repos("q")


def test_rate_limit_with_reset_time(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1798000000"}
    _install(
        monkeypatch,
        _response(403, body={"message": "API rate limit exceeded"}, headers=headers),
    )

    with pytest.raises(GitHubAPIError, match="Rate limited: try again after"):
        GitHubClient(TOKEN).search_repos("q")


def test_secondary_rate_limit_without_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    body = {"message": "You have exceeded a secondary rate limit."}
    _install(monkeypatch, _response(403, body=body))

    with pytest.raises(GitHubAPIError, match="wait at least one minute"):
        GitHubClient(TOKEN).search_repos("q")


def test_forbidden_without_rate_limit_has_no_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(monkeypatch, _response(403, body={"message": "Forbidden"}))

    with pytest.raises(GitHubAPIError) as error:
        GitHubClient(TOKEN).search_repos("q")

    assert "Rate limited" not in str(error.value)


def test_network_error_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, requests.ConnectionError("connection refused"))

    with pytest.raises(GitHubAPIError, match="Could not reach GitHub"):
        GitHubClient(TOKEN).fetch_repo("astral-sh/uv")


def test_timeout_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, requests.Timeout("timed out"))

    with pytest.raises(GitHubAPIError, match="timed out"):
        GitHubClient(TOKEN).fetch_repo("astral-sh/uv")


def test_invalid_json_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _response(200, raw=b"not json"))

    with pytest.raises(GitHubAPIError, match="invalid JSON"):
        GitHubClient(TOKEN).fetch_repo("astral-sh/uv")


def test_errors_never_contain_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _response(401, body={"message": "Bad credentials"}))

    with pytest.raises(GitHubAPIError) as error:
        GitHubClient(TOKEN).fetch_repo("astral-sh/uv")

    assert TOKEN not in str(error.value)


def test_fetch_repo_rejects_bad_name_without_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _install(monkeypatch, _response(body={}))

    with pytest.raises(ValueError, match="owner/name"):
        GitHubClient(TOKEN).fetch_repo("astral-sh/uv/issues")

    assert fake.calls == []


@pytest.mark.parametrize(
    "name", ["astral-sh/uv", "psf/requests", "a/b.c", "user1/my_repo-2", "x/.github"]
)
def test_is_valid_repo_name_accepts(name: str) -> None:
    assert is_valid_repo_name(name)


@pytest.mark.parametrize(
    "name",
    [
        "uv",
        "",
        "/uv",
        "astral-sh/",
        "a/b/c",
        "a/..",
        "a/.",
        "a b/c",
        "a/b?x=1",
        "a/b#c",
    ],
)
def test_is_valid_repo_name_rejects(name: str) -> None:
    assert not is_valid_repo_name(name)
