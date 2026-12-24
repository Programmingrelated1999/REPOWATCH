# RepoWatch

Finds GitHub repositories with early growth potential before they become trending.

## Setup

1. Put your GitHub token in a `.env` file in the project folder: `GITHUB_TOKEN=your_token`
2. Install everything: `uv sync`

## Collect repositories

```bash
uv run repowatch collect                                # default search, up to 100 repos
uv run repowatch collect --query "topic:llm stars:>=50"  # your own GitHub search
uv run repowatch add astral-sh/uv                       # one repo by owner/name
```

- The default search finds repos created in the last 90 days with at least 50 stars, most stars first. Search returns at most 100 repos per run.
- Repos are saved to the SQLite file `data/repowatch.db`, in the folder you run the command from. Set `REPOWATCH_DB_PATH` to use a different file.
- Each repo is stored once, keyed by GitHub's repository ID. Running a command again updates the stored repos with GitHub's latest values, and follows renames. `first_registered_at` keeps the time RepoWatch first saved the repo.
- Only the latest counts are kept. Earlier values are overwritten.
- `subscribers_count` (watchers) is only filled in by `add`, because GitHub's search does not return it. A later `collect` keeps the stored value, so it can be older than `last_fetched_at`.
- Each run is saved in one transaction: if anything fails, nothing from that run is stored.
- On failure the command prints `Error: ...` and exits with code 1. Invalid arguments, such as a repo name without `owner/`, exit with code 2.

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Tests use mocked GitHub responses and a temporary database. They never call GitHub or read `.env`.

## Explore the GitHub data

`notebooks/inspect_github_data.ipynb` fetches one repository and charts its star history, then searches for several, and shows what GitHub returns.

After the setup above, open the notebook in VS Code, choose the `.venv` Python as the kernel, and run the cells from top to bottom.

Notebooks save their output. Clear it before committing if you looked at private repositories.

## Explore the GitHub archive

`notebooks/explore_archive.ipynb` examines monthly exports of GitHub activity: trends, missing days, invalid rows and individual repos.

Put the Parquet files in `data/archive/`, named by month, e.g. `202501.parquet`. Then open the notebook and run it the same way. It only reads the files. Cells that read every file can take about a minute.
