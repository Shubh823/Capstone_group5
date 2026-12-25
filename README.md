# Innovative Newspaper by Role — Shared SQLite Data Layer

Local, reproducible ETL pipeline and SQLite database (`data/newspaper.db`) powering downstream queries for five roles: **DevOps**, **Scrum Master**, **CXO**, **Product Manager**, and **Agile Team**.

> **Scope:** Data layer, views, tests, validation report, data dictionary, and example SQL queries only. No UI, API, newspaper text generation, or LLM calls.

## Quick Start

```powershell
# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Rebuild data/newspaper.db from scratch (deterministic, offline)
python -m pipeline.build

# 3. Run verification tests
python -m pytest -v
```

## Input Files

Source files live directly in `data/` (configurable in `config/settings.yaml`):
- `Project_data.xlsx` (20 sheets)
- `github_pull_requests.json`
- `github_commits_by_sprint.json`
- `copilot_usage.json`
- `copilot_cost.json`
- `README.md`

All files in `data/` are treated as read-only, and `data/` is git-ignored.

## Weeks & Dates

- `as_of_date` is stored in `settings` (default `2026-12-23`, configurable in `config/settings.yaml`).
- Calendar weeks run **Monday–Sunday** and are computed dynamically at query time in `v_week_window`:
  - **Past:** `2026-12-14` to `2026-12-20`
  - **Current:** `2026-12-21` to `2026-12-27`
  - **Next:** `2026-12-28` to `2027-01-03`
- Timestamps are stored as ISO 8601 UTC; dates as `YYYY-MM-DD`.
- **Flow timezone assumption:** Flow `State_Dates_JSON` timestamps lack timezone offsets and are treated as UTC.
- Sprint names like `Prodify\Sprint 23` are normalized to `Sprint 23`.

## Key Cleaning & Modeling Rules

- **Lineage:** Every fact table and role view includes `source_file`, `source_sheet` (or JSON path), and `source_row`.
- **Work items:** `status_group` maps statuses to `done` (`Done`, `Closed`), `in_progress` (`Active`, `Testing`, `Resolved`), `not_started` (`New`, `Refined`), and `removed` (`Removed`). Missing SP stays `NULL`; missing parents and dependencies are kept and flagged in `load_issue`. Excluded columns are not loaded.
- **Teams & people:** `Team Name` in `Project Data` is matched case-insensitively. Teams missing from `Team-Org Map` get organization `Unknown`. Logins match normalized names (lowercased, stripped of spaces/punctuation); unmatched logins are kept and flagged.
- **Flow:** Takes `team_name` from matched `work_item` and preserves sheet team in `source_team`. Historical state differences in Sprints 22–23 are kept as-is.
- **Capacity:** `_TEAM_DAYS_OFF` rows become `scope = 'team'` rows in `day_off`. Daily totals above 8 hours per person are flagged.
- **Copilot cost:** `copilot_cost` contains 6 separate breakdowns (`date`, `team_date`, `sprint`, `sprint_sku`, `team_sprint`, `org_sprint`). **Always filter to exactly one `breakdown` before summing.**
- **Outlier PR:** Merged PRs adding >500,000 lines are flagged (`is_outlier_gt_500k = 1`). `copilot_contribution_sprint` keeps the original percentage and stores an adjusted percentage assuming none of those outlier lines were written by Copilot.
- **Commits:** Exist at sprint grain only (`grain = 'sprint'`). Daily detail comes from `merged_pr_activity` (merged PRs, not raw commits).

## Limitations & Caveats

- GitHub PR data covers only `MosaicHub` (`admin-console`) and `QuickLedger` (`mobile-app`).
- In `copilot_cost`, `InsightHub, QuickLedger` and `(unmapped)` are kept unsplit.
- `Backlog Data` and `Delivery_Performance` are snapshots, not weekly time series.
- `copilot_usage.json` ends on `2026-12-22` (partway through the Current week); `v_source_freshness` reports `Data not updated since 2026-12-22`.
- All personal names/logins are kept local only and never printed in full by pipeline logs.

## Documentation & Reports

- [reports/validation_report.md](reports/validation_report.md) — source read/loaded/skipped counts and `load_issue` summary
- [reports/data_dictionary.md](reports/data_dictionary.md) — table, column, and source mapping reference
- [sql/schema.sql](sql/schema.sql) — full SQLite DDL
- [sql/views.sql](sql/views.sql) — dynamic week, freshness, and role views
- [sql/example_queries.sql](sql/example_queries.sql) — 3+ example queries per role
