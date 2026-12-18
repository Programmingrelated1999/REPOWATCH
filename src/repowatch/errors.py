"""Exceptions raised by RepoWatch."""


class RepoWatchError(Exception):
    """Base class for errors that RepoWatch reports to the user."""


class ConfigError(RepoWatchError):
    """Raised when required configuration is missing or invalid."""


class GitHubAPIError(RepoWatchError):
    """Raised when a GitHub request fails or returns unexpected data."""


class DatabaseError(RepoWatchError):
    """Raised when reading or writing the local database fails."""
