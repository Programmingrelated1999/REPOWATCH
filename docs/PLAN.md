# Plan: Version 2 – Collect Repositories into a Database

**Status:** Approved on 2026-12-18. All six decisions accepted as written.

The previous plan (the exploration notebook) is in git history: commit `fabac4b`.

## Goal

A basic backend that fetches repositories from GitHub and stores them in a local database. Running it again updates the stored repos instead of creating duplicates.

```bash
uv run repowatch collect                                # default search, up to 100 repos
uv run repowatch collect --query "topic:llm stars:>=50"  # your own search
uv run repowatch add astral-sh/uv                       # one repo by name
```

**Out of scope:** history of counts (snapshots, stars per day), growth scoring, scheduling, a web server or API, more than 100 repos per search.

## Which ID to use

**Use GitHub's own repository `id` as our primary key.** We do not need to create our own.

| Option | Problem |
|---|---|
| `full_name`, e.g. `astral-sh/uv` | Changes when a repo is renamed or moved to another owner. A new repo can later take the old name. |
| Our own auto-increment ID | Needs a second lookup on every save to find our ID for GitHub's ID, and gives us nothing extra. |
| **GitHub `id`, e.g. `699532645`** | Assigned by GitHub, returned by both endpoints we use, and stays the same through renames and transfers. |

GitHub's own links already rely on it: the star history response pointed to `/repositories/699532645/stargazers/history`.

Consequences:

- Future tables, such as history from the separate data source, will refer to `repos.id`.
- `full_name` is indexed for lookups but is **not unique**. If a repo is renamed and another repo takes the old name, both rows stay valid.
- On each save, `full_name` is updated, so renames are followed automatically.

If we later add a non-GitHub source, we would add our own ID then. That is not planned.

## Database

**SQLite**, through Python's built-in `sqlite3`. It needs no server and no new dependency, which suits a tool run on one machine.

- File: `data/repowatch.db`. It can be changed with the environment variable `REPOWATCH_DB_PATH`.
- `data/` is added to `.gitignore`.
- Tables are created on start-up if they do not exist yet.

### Table `repos`: one row per repository

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER PRIMARY KEY | GitHub's repository ID |
| `full_name` | TEXT NOT NULL | Indexed, not unique |
| `description` | TEXT | Can be null |
| `html_url` | TEXT NOT NULL | |
| `language` | TEXT | Can be null |
| `topics` | TEXT NOT NULL | JSON list, e.g. `["python", "cli"]` |
| `is_fork` | INTEGER NOT NULL | 0 or 1 |
| `is_archived` | INTEGER NOT NULL | 0 or 1 |
| `stars_count` | INTEGER NOT NULL | Latest value. Taken from GitHub's `stargazers_count` field. |
| `forks_count` | INTEGER NOT NULL | Latest value |
| `open_issues_count` | INTEGER NOT NULL | Latest value; includes open pull requests |
| `subscribers_count` | INTEGER | Latest known value. Search does not return it, so a search keeps the stored value, which can then be older than `last_fetched_at`. Null if the repo was only ever found by search. |
| `created_at` | TEXT NOT NULL | On GitHub; ISO 8601, UTC |
| `pushed_at` | TEXT | On GitHub; can be null |
| `first_registered_at` | TEXT NOT NULL | When RepoWatch first stored the repo. Never changed after that. |
| `last_fetched_at` | TEXT NOT NULL | When RepoWatch last updated it |

Each save is an insert-or-update on `id`. Every column except `first_registered_at` is replaced with what GitHub just returned. The exception is `subscribers_count`: when GitHub did not return it, the stored value is kept (review finding REV-002).

### History: not stored yet

The `repos` table keeps only the latest counts. Each run overwrites the previous values. Past counts, such as stars per day, will come from a separate data source. We will design history tables after examining that data, in a separate plan.

### Schema changes later

There is no migration tool. The schema version is stored with SQLite's `user_version` setting, so a later change can detect an older database and update it. That later change will need its own plan.

## Approach

```
main.py ──> github/client.py ──> GitHub API
   │
   ├──> models.py   (Repo dataclass, built from GitHub's JSON)
   └──> db.py       (create tables, save repos)
```

- `GitHubClient` moves the notebook's request and error handling into the package. The notebook itself is not changed.
- `Repo.from_api()` turns GitHub's JSON into a dataclass. `db.py` only accepts `Repo` objects, never raw JSON.
- One `collect` or `add` run is saved in a single transaction: if anything fails, nothing from that run is stored.
- `main()` prints a short result, e.g. `Saved 42 repos (37 new, 5 updated).`
- `collect` uses the notebook's default search: repos created in the last 90 days with at least 50 stars, most stars first.

### Errors

All failures print a short message and exit with code 1, without a traceback. GitHub errors behave as in the notebook, including the rate-limit hint. Database errors are wrapped in a `DatabaseError`. The token is never printed.

## Affected files

| File | Change |
|---|---|
| `src/repowatch/config.py` | New: API constants, token, database path |
| `src/repowatch/errors.py` | New: `RepoWatchError`, `ConfigError`, `GitHubAPIError`, `DatabaseError` |
| `src/repowatch/github/__init__.py` | New: empty |
| `src/repowatch/github/client.py` | New: `GitHubClient.fetch_repo()`, `GitHubClient.search_repos()` |
| `src/repowatch/models.py` | New: `Repo` dataclass |
| `src/repowatch/db.py` | New: `connect()`, `create_tables()`, `save_repos()` |
| `src/repowatch/main.py` | **Replace** the old prototype with the `collect` and `add` commands |
| `src/repowatch/__init__.py` | Remove the "Hello" `main()` |
| `pyproject.toml`, `uv.lock` | Entry point becomes `repowatch.main:main`; add `pytest` and `ruff` |
| `.gitignore` | Add `data/` |
| `tests/` | New, mirroring `src/repowatch/` |
| `README.md` | How to collect repos and where they are stored |

## Dependencies

- Runtime: none new. `sqlite3` is part of Python.
- Development: `pytest` and `ruff`, which the project docs say to run.

## Testing

Tests use mocked GitHub responses and a temporary database. They never call GitHub or read `.env`.

- **Client:** URL, headers, parameters, timeout, and each error case.
- **Models:** full repo, search result without `subscribers_count`, null fields.
- **Database:**
  - Saving a new repo, then saving it again, gives one `repos` row with the latest values.
  - `first_registered_at` does not change on update.
  - A renamed repo updates `full_name` in the same row.
  - Two repos can share a `full_name`.
  - A failure partway through stores nothing.
- **Commands:** `collect` and `add`, a bad repo name, an empty search, exit codes.

Checks: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`

The first run against real GitHub is done by you, because project settings block me from reading `.env`.

## Decisions for approval

1. Use GitHub's `id` as the primary key, with no ID of our own.
2. Use SQLite, stored in `data/repowatch.db`.
3. Store only the latest counts in `repos`, with no history table for now.
4. Repos come from two commands: `collect` for a search and `add` for one repo by name.
5. Replace the old prototype in `src/repowatch/main.py`.
6. Add `pytest` and `ruff` as development dependencies.

## Implementation notes

Details settled during implementation that the plan above did not spell out.

- **Exit codes:** runtime failures (GitHub, database, missing token) exit with code 1, as planned. Invalid arguments, such as a missing command or a repo name not in `owner/name` form, exit with code 2. That is `argparse`'s standard code for usage errors.
- **Repo name check:** `add` accepts only `owner/name` made of letters, digits, `-`, `_` and `.`. This stops a name like `a/b/../c` from changing the request path. The check is `is_valid_repo_name()` in `github/client.py`, used by both the command line and `GitHubClient.fetch_repo()`.
- **Timestamps:** all stored as ISO 8601 UTC text to the second, e.g. `2026-12-18T09:00:00Z`. One run uses one `last_fetched_at` value for every repo it saves.
- **Empty search:** prints `No repos matched the search. Nothing was saved.` and exits with code 0, without creating the database.
- **`.env`:** read by `main()` only, so the rest of the package and the tests read environment variables directly.
- **Search warnings:** GitHub's `incomplete_results` flag is not reported yet.
- **Ruff:** import sorting (`I`) is enabled in `pyproject.toml`, which `docs/code-style.md` relies on.
