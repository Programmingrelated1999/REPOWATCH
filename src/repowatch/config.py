"""Settings and constants, read from environment variables where they can change."""

import os
from pathlib import Path

from repowatch.errors import ConfigError

API_BASE_URL = "https://api.github.com"
API_VERSION = "2026-03-10"
TIMEOUT_SECONDS = 10

# GitHub's maximum page size for search. This version fetches one page only.
SEARCH_PAGE_SIZE = 100
DEFAULT_SEARCH_DAYS = 90
DEFAULT_MIN_STARS = 50

# Relative to the folder the command is run from.
DEFAULT_DB_PATH = Path("data") / "repowatch.db"


def get_github_token() -> str:
    """Return the GitHub token from the GITHUB_TOKEN environment variable."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise ConfigError(
            "GITHUB_TOKEN is missing. Add GITHUB_TOKEN=... to .env "
            "or set it in your environment."
        )
    return token


def get_db_path() -> Path:
    """Return the database path from REPOWATCH_DB_PATH, or the default path."""
    value = os.environ.get("REPOWATCH_DB_PATH", "").strip()
    return Path(value) if value else DEFAULT_DB_PATH
