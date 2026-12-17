# Plan: Version 1 – Notebook for Exploring GitHub Data

**Status:** Approved and implemented. The first run with a real token is still to be done by the user.

## Goal

One Jupyter notebook, `notebooks/inspect_github_data.ipynb`, for playing with GitHub's API data. It fetches one repo, then several repos, so we can see which fields are useful before designing the application.

**Out of scope:** changes to `src/`, a command-line script, growth scoring, saving data.

## Notebook layout

Each step is its own cell, so it can be edited and re-run separately.

| # | Cell | What it does |
|---|---|---|
| 1 | Setup | Imports, loads `GITHUB_TOKEN` from `.env`, sets API constants. Stops with a clear message if the token is missing. |
| 2 | Helper | `github_get(path, params)`: sends one GET request and returns the JSON. Used by every later cell. |
| 3 | **One repo: settings** | `OWNER = "astral-sh"`, `REPO = "uv"` – edit and re-run. |
| 4 | One repo: raw | Shows every field GitHub returns. |
| 5 | One repo: summary | Shows only the fields related to growth. |
| 6 | **Several repos: settings** | `QUERY`, `SORT`, `LIMIT` – edit and re-run. |
| 7 | Several repos: table | Runs the search and shows one row per repo. |
| 8 | Compare fields | Lists fields present for one repo but missing from search results. |
| 9 | Playground | Example of sorting and filtering the table, then an empty cell. |

Short text cells explain each section. Cells 5, 8 and 9 reuse data already fetched, so re-running them does not send another request.

## API

Reference: GitHub REST docs, version `2026-03-10`.

| Purpose | Endpoint | Limit with token |
|---|---|---|
| One repo | `GET /repos/{owner}/{repo}` | 5,000 requests/hour |
| Several repos | `GET /search/repositories` | 30 requests/minute |

Headers: `Accept: application/vnd.github+json`, `Authorization: Bearer <token>`, `X-GitHub-Api-Version: 2026-03-10`, `User-Agent: repowatch`.

Default search: repos created in the last 90 days with at least 50 stars, most stars first, 10 results. `LIMIT` can go up to 100, GitHub's maximum for one page.

### Growth-related fields

`full_name`, `description`, `language`, `topics`, `stargazers_count`, `forks_count`, `open_issues_count`, `subscribers_count`, `created_at`, `pushed_at`

Things to check in the notebook, as the docs pages read do not state them:

- Does `watchers_count` just repeat the star count, with `subscribers_count` as the real number of watchers?
- Is `subscribers_count` missing from search results? Cell 8 answers this.

Both endpoints return **current totals only**. Star growth over time comes from a separate endpoint: see "Addition: star history" below.

## Errors and token safety

- `github_get` sets a 10-second timeout and raises a readable error containing the status code and GitHub's message. For rate limits, it also shows when to try again.
- It does not retry automatically.
- The token and request headers are never displayed. Notebooks save their output in the file, so anything displayed could end up in git.
- The notebook is delivered without saved output.

## Affected files

| File | Change |
|---|---|
| `notebooks/inspect_github_data.ipynb` | New |
| `pyproject.toml`, `uv.lock` | Add development dependencies |
| `README.md` | Short note on opening the notebook (currently empty) |

The helper stays inside the notebook for now. It moves to `src/repowatch/github/` when the application needs it.

## Dependencies

Development only, so the application itself gains nothing:

- `ipykernel`: required to run a notebook in VS Code or another editor.
- `pandas`: displays repos as a table that can be sorted and filtered.

## Testing

1. Check that the file is a valid notebook.
2. Run all cells in order against fake GitHub responses, including a missing token, 404, rate limit, and empty search.
3. Confirm the file contains no saved output and no token.
4. The user runs it with the real token, because project settings block Claude from reading `.env`.

No permanent test files are added, since this is an exploration notebook and not application code.

---

# Addition: Star History

**Status:** Approved and implemented. The first run with a real token is still to be done by the user.

## Goal

Add a section to the notebook that shows how a repo's stars grew over time. It uses `OWNER` and `REPO` from section 3, which are already set to `astral-sh` / `uv`.

## API

`GET /repos/{owner}/{repo}/stargazers/history` returns the number of stars per calendar week, newest first.

- `per_page`: up to 30 weeks. `page`: up to 100.
- Each week has `week` (start time), `total`, and `days` (seven daily counts, starting on Sunday).

Checked against the live API on 2026-12-17, without a token:

| Check for `astral-sh/uv` | Result |
|---|---|
| Requests needed for the full history | 6 |
| Weeks returned | 168, no duplicates |
| Sum of weekly counts | 93,378 – the same as `stargazers_count` |
| Page after the last one | Empty list |

**Not chosen:** `GET /repos/{owner}/{repo}/stargazers`, which lists each person who starred. It would need over 900 requests for `uv`, and GitHub announced in June 2026 that access will be limited to a repo's admins and collaborators.

## New cells

Placed after the one-repo summary, as section 4. Later sections move down by one number.

| Cell | What it does |
|---|---|
| Fetch | `fetch_star_history(owner, repo)` requests pages until one has fewer than 30 weeks, then returns a table: `week`, `new_stars`, `total_stars`. Shows the latest 10 weeks. |
| Charts | Two line charts, one above the other: total stars, and new stars per week. |

Weeks before the first star are removed, because `uv` has several months of zeros before its launch.

## Changes to existing cells

- `github_get`: the return type changes to `Any`, because this endpoint returns a list and not an object. Its behaviour stays the same.
- Section numbers in headings, including the reference to "Section 5" above the search table.

## Limits to explain in the notebook

- The current week is incomplete, so its count looks low. The weekly chart leaves it out; the table and the total include it.
- The weekly counts add up to today's total, which suggests that removed stars are not counted. Past totals may therefore be lower than what was shown at the time.
- GitHub does not guarantee that weeks line up with UTC.

## Affected files

| File | Change |
|---|---|
| `notebooks/inspect_github_data.ipynb` | New section and the small changes above |
| `pyproject.toml`, `uv.lock` | Add `matplotlib` as a development dependency |
| `README.md` | Mention star history |

`matplotlib` is needed because pandas uses it to draw charts.

## Testing

1. Re-run every cell against fake responses, including several pages, exactly 30 weeks, a repo with no stars, and an error on a later page.
2. Check the totals, the week order, and that the current week is left out of the weekly chart.
3. Run the new section against the live API for `astral-sh/uv` without a token, and look at the charts.
4. Deliver the notebook without saved output.
