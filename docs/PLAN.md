# Plan: Version 3 – Training Data for a Trending Predictor

**Status:** Revision 7. Step 1, the notebook, was approved and built on 2026-12-20. Later steps are outlines and need their own approval.

The previous plan is in `docs/archieved_documentation/V_002.md`.

**Changed in revision 7:** the data is explored in a notebook before anything else is built. The planned commands `load-archive` and `archive-status` are dropped. Whether a pipeline is needed is decided after step 1.

## Goal

Build a dataset that can answer: *given a repo's recent activity, will it appear in the trending list in the coming days?*

"Trending" means appearing in a dataset of top trending repos by day, which will be imported later.

The dataset must include many repos that never trended, or a model has nothing to compare the trending ones with.

## Steps

| Step | What | Status |
|---|---|---|
| **1** | Explore the archive in `notebooks/explore_archive.ipynb` | Built. You examine the data and note the findings. |
| 2 | Match the trending dataset to repo IDs | Needs the file |
| 3 | Build training examples with adjustable settings | After steps 1 and 2 |
| 4 | Train a first model | After step 3 |

## Step 1: explore the archive

The notebook reads the 24 Parquet files in `data/archive/` with DuckDB, where they are. Nothing is imported or changed. It covers column types, monthly and daily trends, missing days, value ranges, validity rules, single repos, and the most-starred repos of a period.

`duckdb` is a development dependency for now, because only the notebook uses it.

### First results

From running the notebook on all 550,291,691 records:

**The files are well formed.** There are no duplicates, negative numbers or missing days. The only invalid rows are 359 with a blank `id` and name, which can be left out. `id` and `day` are stored as different types in different months, which the notebook converts.

**Record counts hide a large loss of events.** Records stay near 25 to 30 million a month until June 2026, but the stars recorded per day fall much earlier:

| Period | Records per month | Stars per day |
|---|---|---|
| January to May 2025 | 27 to 30 million | 176,000 to 230,000 |
| June to September 2025 | 25 to 26 million | 121,000 to 134,000 |
| October 2025 to February 2026 | 21 to 26 million | 77,000 to 95,000 |
| March to April 2026 | 29 to 30 million | 60,000 to 65,000 |
| May 2026 | 30 million | 32,000 |
| June 2026 | 29 million | 10,000 |
| July to August 2026 | 22, then 11 million | 2,000 to 3,000 |
| September to December 2026 | 1 to 15 million | 4,000 to 30,000 |

Forks, pull requests and comments fall in a similar way, while pushes stay high until August 2026. Pushes therefore keep the record count up.

- 9 to 14 October 2025 have almost no data.
- The fall is gradual, so there is no single date when the data goes bad.

### What this means for training

The earlier idea of training on January 2025 to March 2026 and testing on April to July 2026 **does not work**, because the test months have lost most of their stars. The months to use are decided after step 1. Two things to consider:

- The same star count means different things in different months. Comparing each repo with that day's total, or ranking repos within a day, is safer than using raw counts.
- Comparing some repos with GitHub's weekly star history would show how much each month is missing.

## Do we need a pipeline?

Not to import the archive: the files do not change and DuckDB reads them directly.

Step 3 is different. If a model does not work, we will want to rebuild the training examples with other settings. So step 3 should be one command that reads its settings from one place and saves them with each result:

| Setting | Example |
|---|---|
| Months for training and testing | To be decided |
| Days of activity the model sees | 28 |
| Days ahead to predict | 7 |
| Number of non-trending repos per group | 1,000 |
| Days to leave out | 9 to 14 October 2025 |

Trying again then means changing a setting and running the command. The archive never has to be imported again.

## Step 2 outline: the trending dataset

The trending data is one row per repo per trending day, kept as a file that DuckDB reads.

The main risk is **matching**. Trending lists usually give a name, such as `astral-sh/uv`, while the archive uses IDs. Names change and can be reused, so we match on the name the archive recorded around the same day. Repos that cannot be matched are counted and reported, not silently dropped.

We also check that the dataset covers the months chosen in step 1, and whether it lists all languages together or each one separately.

## Step 3 outline: training examples

Each example is one repo at one **cutoff date**, saved to a Parquet file:

```
   28 days of activity │ next 7 days
   model input         │ did it appear in the trending list?
                    cutoff
```

The 28 and 7 days are starting suggestions, with one cutoff per week.

- **Trended:** every matched repo that first appears in the trending list during the 7 days. There will be few, so we keep them all.
- **Did not trend:** a random sample from the rest, split by stars recorded in the 28 days (0, 1 to 4, 5 or more). This includes repos with no stars, and repos with early stars that went nowhere.
- **Weights:** each example stores how many repos it represents, because trending repos will be far more common in the dataset than in reality.
- **Already trended:** repos on the list before the cutoff are left out, since the aim is to spot them *before* they trend.
- **No information from the future:** model input comes only from before the cutoff. The last training answers must also end before the first test cutoff.
- **The 100 stored repos** are not added. They were picked because they are famous.

A trending repo with no archive rows before its cutoff cannot be predicted from this data. We will report how often that happens, because it limits how good any model can be.

## Other notes on the archive data

- One row per repo per day. About 94% of rows have 0 stars.
- Some IDs have more than one name, because of renames. Always join on `id`.
- **Missing rows:** a repo has no row on days when nothing was recorded. It may have been quiet, the archive may have missed it, or it may not have existed yet. We keep these days missing and do not store zeros. The number of days a repo was seen can be a model input.
- [Google's open source team](https://opensource.googleblog.com/2026/09/how-much-should-you-trust-your-oss-data.html) also reports that GH Archive has been losing events since 2025.
- Recent months are too incomplete for live predictions, which will need another source, such as the GitHub API. That is a separate plan.
- `202612.csv` is not ignored by git, so `git add .` would commit 84 MB. December is also in `data/archive/`, so the CSV can be deleted.
