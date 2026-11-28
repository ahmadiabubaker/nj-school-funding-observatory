# New Jersey School Funding Observatory

CS 210 final project. Abubaker Ahmadi (aa4095) and Sohaila Elkhateeb (sse64).
Project state, scope, and standing decisions are tracked in `CLAUDE.md` and
`docs/decisions.md` — read those first.

## Prerequisites

- Python **3.13** (pinned; the project does not use the `python` that may be
  on PATH from msys2/Git Bash, which has no pip and no third-party packages).
  On this machine that is `C:\Users\<you>\AppData\Local\Programs\Python\Python313\python.exe`,
  also reachable as `py -3.13`.
- Docker Desktop, with its engine actually running (`docker ps` must succeed,
  not just `docker --version`).
- Git.

## One-time setup

```bash
# from the project root
py -3.13 -m venv .venv
./.venv/Scripts/python.exe -m pip install --upgrade pip
./.venv/Scripts/python.exe -m pip install -r requirements.txt

cp .env.example .env   # defaults are fine for local development; do not commit .env
```

## Rebuild the database from empty

```bash
docker compose up -d
# wait for health: docker inspect -f '{{.State.Health.Status}}' njfo_db   -> "healthy"

./.venv/Scripts/python.exe scripts/run_recent_slice.py
```

`scripts/run_recent_slice.py` runs, in order: schema migrations
(`db/apply_migrations.py`), the four source loaders for the first vertical
slice (2024-25 enrollment, FY2025 state aid, FY2024 audited spending, 2024-25
SPR demographics/math), and validation
(`scripts/validation/validate_recent_slice.py`, which writes
`data/audit/recent_slice_validation.json`).

To run any one step by hand:

```bash
./.venv/Scripts/python.exe db/apply_migrations.py
./.venv/Scripts/python.exe scripts/loaders/load_enrollment_2025.py
./.venv/Scripts/python.exe scripts/loaders/load_aid_fy2025.py
./.venv/Scripts/python.exe scripts/loaders/load_spending_fy2024.py
./.venv/Scripts/python.exe scripts/loaders/load_spr_2025.py
./.venv/Scripts/python.exe scripts/loaders/classify_district_types_draft.py  # draft, unverified -- see docs/decisions.md
./.venv/Scripts/python.exe scripts/validation/validate_recent_slice.py
```

To reset and rebuild from a clean schema (destroys all loaded rows, not the
source files under `data/raw/`, which this project never writes to):

```bash
docker exec -i njfo_db psql -U njfo -d njfo -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
./.venv/Scripts/python.exe scripts/run_recent_slice.py
```

## Expected row counts after the first vertical slice

Verified 2026-11-27 against the live database (see
`data/audit/recent_slice_validation.json` for the full report):

| Table (scope) | Rows |
| --- | --- |
| `district` (all districts seen, including 86 charters) | 771 |
| `enrollment` (school_year = 2025) | 666 |
| `district_demographic` (school_year = 2025) | 666 |
| `state_aid` (fiscal_year = 2025, category cells) | 5,202 across 578 districts |
| `spending` (fiscal_year = 2024) | 670 |
| `assessment_math_grade` (school_year = 2025) | 3,312 |

Zero duplicate keys on every unique constraint checked. Aid-category sums
independently re-derived from the source workbook match the database for
578/578 districts, within $1.

## Run the four required saved SQL queries

```bash
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/01_county_year_aid_summary.sql
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/02_year_over_year_aid.sql
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/03_cohort_eligibility_cte.sql
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/04_aid_enrollment_full_outer.sql
```

Saved output from the last run is under `data/audit/query_output/`. Query 2
(LAG/RANK year-over-year) correctly returns 0 rows today: only fiscal_year
2025 is loaded so far, so no district has a prior year yet. The file explains
this and includes a direct sanity check of the underlying view.

## Entity-relationship diagram

`db/er_diagram.md` (Mermaid; renders directly on GitHub and in most Markdown
viewers).

## Validate

```bash
./.venv/Scripts/python.exe scripts/validation/validate_recent_slice.py
```

Writes `data/audit/recent_slice_validation.json`: row counts, duplicate-key
checks, suppression-reason counts, an independent aid-category sum check
against the source workbook, and three hand-traced districts.

## API and frontend

Not yet implemented (`api/`, `web/` are empty placeholders). See
`docs/project_plan.md`, "Work schedule and acceptance gates," for the planned
Dec 1-4 build order.

## What this project never does

- Never writes to or overwrites anything under `data/raw/`. Loaders only
  read from there; parsed output lives in the database.
- The API (once built) never parses source workbooks or trains models on a
  request; it serves precomputed results with parameterized, read-only
  queries.
- No secrets in the repository. `.env` is gitignored; `.env.example` has
  placeholder values only.
