from pathlib import Path

import pytest

from repowatch.config import DEFAULT_DB_PATH, get_db_path, get_github_token
from repowatch.errors import ConfigError


def test_get_github_token_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "  test-token \n")

    assert get_github_token() == "test-token"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_get_github_token_missing_raises(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    else:
        monkeypatch.setenv("GITHUB_TOKEN", value)

    with pytest.raises(ConfigError, match="GITHUB_TOKEN"):
        get_github_token()


def test_get_db_path_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REPOWATCH_DB_PATH", raising=False)

    assert get_db_path() == DEFAULT_DB_PATH == Path("data/repowatch.db")


def test_get_db_path_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPOWATCH_DB_PATH", "/tmp/other.db")

    assert get_db_path() == Path("/tmp/other.db")
