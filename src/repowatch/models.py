"""Data structures built from GitHub's JSON."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Self

from repowatch.errors import GitHubAPIError


@dataclass(frozen=True)
class Repo:
    """A GitHub repository with the fields RepoWatch stores."""

    id: int
    full_name: str
    description: str | None
    html_url: str
    language: str | None
    topics: list[str]
    is_fork: bool
    is_archived: bool
    stars_count: int
    forks_count: int
    open_issues_count: int
    subscribers_count: int | None
    created_at: datetime
    pushed_at: datetime | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Self:
        """Build a Repo from a repository object returned by GitHub."""
        try:
            return cls(
                id=data["id"],
                full_name=data["full_name"],
                description=data.get("description"),
                html_url=data["html_url"],
                language=data.get("language"),
                topics=list(data.get("topics", [])),
                is_fork=bool(data["fork"]),
                is_archived=bool(data["archived"]),
                stars_count=data["stargazers_count"],
                forks_count=data["forks_count"],
                open_issues_count=data["open_issues_count"],
                # Search results do not include this field.
                subscribers_count=data.get("subscribers_count"),
                created_at=_parse_time(data["created_at"]),
                pushed_at=_parse_time(data["pushed_at"])
                if data.get("pushed_at")
                else None,
            )
        except (KeyError, TypeError, ValueError) as e:
            raise GitHubAPIError(
                f"GitHub returned repository data in an unexpected format "
                f"({type(e).__name__}: {e})"
            ) from e


def _parse_time(value: str) -> datetime:
    """Parse one of GitHub's ISO 8601 timestamps into a UTC datetime."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        # Without an offset, astimezone() would assume the machine's local time.
        raise ValueError(f"timestamp {value!r} has no time zone")
    return parsed.astimezone(UTC)
