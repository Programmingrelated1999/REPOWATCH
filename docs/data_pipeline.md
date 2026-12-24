# Data pipeline: cleaning the archive

**Status:** suggestions only. Nothing here has been approved or built. It is based on the outputs saved in `notebooks/explore_archive.ipynb` on 2026-12-24, covering all 24 files (550,291,691 records, January 2025 to 17 December 2026).

The goal is a pipeline that can be re-run with different settings if the first model does not work, without editing code.

## 1. What the notebook shows

| Area | Result | What cleaning has to do |
|---|---|---|
| Column types | `id` is `INT64` up to November 2025 and `DOUBLE` from December 2025. `day` is `DATE` up to October 2026 and `TIMESTAMP` in November and December 2026. | Convert to one type: `id` to `BIGINT`, `day` to `DATE` |
| Decimal IDs | 0 rows | Converting `id` loses nothing |
| Blank `id` and name | 359 rows, holding 14,059 forks (0.1% of all forks) | Drop them |
| Duplicates (same repo and day) | 0 | Check each run, don't fix |
| Negative numbers, bad names, wrong month, impossible counts | 0 | Check each run, don't fix |
| Missing days | 0. December 2026 ends on the 17th. | Mark December 2026 as a partial month |
| Outage | 9 to 13 October 2025 have 11,000 to 15,000 records, against about 890,000 usually. 14 October has 138,000. | Flag these days |
| Event loss | Stars per day fall from about 213,000 (January to April 2025) to about 2,500 (July to August 2026), while pushes stay high | Flag it per day and per event type, and let the settings decide (section 3) |
| Very large values | One repo had 110,372 pushes in a day, another 117,982 issue events, another 12,281 stars | Keep them. They are probably bots or automation, which is a feature decision, not cleaning. |
| Repo history | 160,744,891 different repos. In a 10% sample, about 10% of repos have 5 or more days of data (the notebook rounds this to one decimal). | Nothing in cleaning. It matters for building training examples (step 3). |

### The 359 blank rows are not random

Your findings call them "random days with no id". The numbers show a pattern: **there is exactly one blank row per day**, starting on 1 December 2025. From December 2025 to June 2026 there is one on every day (31, 31, 28, 31, 30, 31, 30). After that there are fewer (23, 20, 30, 29, 28, 17), and the total is exactly 359.

Every blank row has forks and people, but 0 pushes, 0 stars, 0 issue events and 0 pushers. This looks like fork events with no repo recorded, which BigQuery's `GROUP BY` put together into one blank group per day. They can't be tied to any repo, so dropping them is right. The pipeline should check that there is **at most one per day**. More than that would mean a new problem, not this known one.

### Where the type changes probably come from

`DOUBLE` appears in December 2025, which is the same month the blank IDs start. pandas stores a whole-number column that has a blank as a decimal (float) column, and `csv_to_parquet.py` goes through pandas, so this is the most likely cause. I have not confirmed it, because the 2026 files were made outside that script. The `TIMESTAMP` in November and December 2026 probably comes from a different conversion of those two months. The pipeline should check that every `TIMESTAMP` is exactly midnight before converting it to `DATE`. The notebook has not checked that yet.

## 2. Your finding on months, and why I disagree

Your findings say: *use all months, since the lower event counts seem to be a continuing behaviour*, and *leave out no days*. I think the data shows a recording problem, not a change in how people use GitHub:

1. **Stars fell 99% while pushes rose.** February 2025 had 230,440 stars per day and August 2026 had 2,231, about 100 times fewer. In July 2026, pushes per day (3,637,705) were higher than in any month of 2025. Real users don't stop starring while pushing more than ever.
2. **September 2026 jumps and falls back.** Stars per day went up 1,260% in one month, then down 74% the next. Real behaviour doesn't move like that, but recording that comes back for a while does.
3. **The outage in October 2025.** Your note in section 6 calls 9 to 14 October 2025 a likely outage. On those days the records are about 1.5% of normal, so they should be left out, even though "days to leave out" says none.
4. **The same repo, different months.** In the earlier run, `astral-sh/uv` went from 3,507 recorded stars in January 2025 to 10 in July 2026.
5. **An outside source agrees.** [Google's open source team](https://opensource.googleblog.com/2026/09/how-much-should-you-trust-your-oss-data.html) reports that GH Archive has kept only about half of its events since 2025, and as little as 20% for some event types in 2026.

### Why it matters for this model in particular

The trending list comes from a separate dataset, which doesn't lose events. So in a month where only 1% of stars were recorded, a repo that trended looks almost starless in its 28 days of input. If the model is trained on all months together, it partly learns *which month it is* rather than *what a rising repo looks like*.

Dividing by each day's total or ranking within a day fixes a loss that is spread evenly. **It can't bring back events that were never recorded.** A new repo with 3 stars in a week shows 0 when only 1% of stars are kept. Those small, early repos are exactly the ones this project wants to spot.

### Estimated share of stars kept

This table divides each month's stars per day by the January to April 2025 average (213,060). GitHub was growing, not shrinking, so the real loss is probably a little larger than shown.

| Months | Stars kept |
|---|---|
| January to April 2025 | 94% to 108% |
| May 2025 | 82% |
| June to September 2025 | 57% to 63% |
| October 2025 to February 2026 | 36% to 45% |
| March to April 2026 | 28% to 31% |
| May 2026 | 15% |
| June 2026 | 5% |
| July to August 2026 | 1% |
| September 2026 | 14% |
| October to December 2026 | 2% to 4% |

**My suggestion:** train and test on January 2025 to April 2026, leave out 9 to 14 October 2025, and use within-day ranks or shares. Keep May 2026 onwards as an experiment that a setting can switch on. That way your "use all months" idea can still be tried, and the two results compared. It is your decision. The pipeline below supports either choice.

## 3. Suggested pipeline

One command, which re-reads the original files and never changes them. There is no Airflow and no scheduler. It is a few steps that run in order and stop at the first error.

```
data/archive/*.parquet   (original, never changed)
        │
        ▼
1. check      ── column names and types match what we expect; stop on anything new
2. clean      ── convert types, drop the blank-ID rows, check every rule
3. write      ── one cleaned file per month in data/clean/
4. day flags  ── data/clean/day_quality.parquet: one row per day, with flags
5. record     ── data/clean/manifest.json: what went in, what came out, the settings
        │
        ▼
step 3 (training examples) reads data/clean/ + day_quality + its own settings
```

### Why write cleaned files instead of using a view?

The cleaning itself is small (two conversions and one filter), so a DuckDB view would also work. Writing one file per month adds three things you asked about earlier:

- **Tracking:** each month is checked and recorded on its own. If month 14 fails, months 1 to 13 are done and you know exactly which one broke.
- **Resuming:** months whose original file hasn't changed are skipped on the next run.
- **One format:** later steps, and any other tool, read clean types without needing the conversions.

Each month is written to a temporary name and renamed only after its checks pass, so a failed run never leaves a half-written file. The cleaned files would be about the same size as the originals (around 19 GB), and there are about 67 GB free.

### Step 4: flags, not deletions

Cleaning doesn't remove any days. It records how good each day looks, and the training-example step decides what to use. Changing which months or days to use then means changing a setting, not re-running the cleaning.

| Column | Meaning |
|---|---|
| `day`, `records`, and totals for each event type | From the cleaned data |
| `records_vs_recent`, `stars_vs_recent` | The day divided by the median of the 28 days before it, as in notebook section 6 |
| `stars_kept`, `forks_kept`, `pushes_kept`, … | The day divided by a fixed reference period (January to April 2025, same weekday) |
| `outage` | Records below half of recent days |
| `partial_month` | The month's file doesn't cover every day |

Both comparisons are needed. **The 28-day comparison misses slow declines:** it flags 9 to 14 October 2025 but stops flagging from 8 November 2026, because by then the recent days are low too. Records in November and December 2026 are about 93,000 and 75,000 per day, against about 890,000 in 2025, and none of those days are flagged after 7 November. The fixed reference catches that.

### Step 5: the run record

`manifest.json` makes every run checkable afterwards. For each month it records:

- the original file's name, size and modification time (to detect changes)
- rows read, rows dropped (with the reason) and rows written, where read = dropped + written
- the totals of each count column before and after, which must differ only by the dropped rows
- the result of every rule from notebook section 8

For the whole run it records the settings used, the git commit and the time.

## 4. Settings

These are kept in one file, such as `pipeline.toml`. Python 3.12 reads TOML without an extra package.

```toml
[clean]
reference_start = "2025-01-01"     # fixed period that counts as "normal"
reference_end   = "2025-04-30"
recent_days     = 28               # window for the recent comparison
min_recent_days = 14
low_share       = 0.5              # below half of normal counts as low
max_blank_ids_per_day = 1

[select]                           # read by step 3, not by cleaning
train_start = "2025-01-01"
train_end   = "2026-01-31"
test_start  = "2026-02-01"
test_end    = "2026-04-30"
exclude_outage_days = true
min_stars_kept      = 0.25         # leave out days below this; 0 = use every day
```

The `[select]` values are examples only. `min_stars_kept = 0.25` gives the January 2025 to April 2026 suggestion, and `0` gives your "all months" option.

## 5. Fix at the source

Making future exports consistent is cheaper than converting them afterwards. For `csv_to_parquet.py`:

- Keep `id` as a whole number with blanks allowed (for example `dtype_backend="pyarrow"` or the `Int64` type), so it doesn't turn into `DOUBLE`.
- Keep `day` as a date, not a timestamp.
- Don't catch every exception and carry on. Right now a failed month prints a line and the loop moves on, which is easy to miss. This is also the `ruff` BLE001 error in that file.
- Write to the project's `data/archive/` instead of a fixed `Downloads` path.

## 6. What this would change

For reference only, until a plan is approved.

| File | Change |
|---|---|
| `src/repowatch/archive/clean.py` (new) | The five steps above |
| `src/repowatch/main.py` | A new command, such as `repowatch clean-archive` |
| `pipeline.toml` (new) | The settings |
| `pyproject.toml` | `duckdb` moves from the dev group to the main dependencies, since the package would use it |
| `tests/` | Rules tested on small Parquet files built in the tests, such as a blank ID, a `DOUBLE` ID, a `TIMESTAMP` day, a duplicate, and a failed month that leaves no file behind |
| `docs/PLAN.md` | Links here and records the months you choose |

## 7. Decisions for you

1. Which months to train and test on: all months, January 2025 to April 2026, or both as two experiments.
2. Whether 9 to 14 October 2025 are left out.
3. Whether to write cleaned files (as suggested) or use a view only.
4. Whether to fix `csv_to_parquet.py` now or only when you next export.
