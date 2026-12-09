# New Jersey School Funding Observatory

CS 210 final project. Abubaker Ahmadi (aa4095) and Sohaila Elkhateeb (sse64).
Implementation decisions and validation evidence are tracked in
`docs/decisions.md` and `data/audit/`.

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

## Full historical load (every available year)

```bash
docker compose up -d
# wait for health, as above

./.venv/Scripts/python.exe scripts/run_full_load.py
```

`scripts/run_full_load.py` runs migrations, every recent-slice loader, every
historical loader (`load_enrollment_historical.py`, `load_aid_historical.py`,
`load_spending_historical.py`, `load_spr_historical.py` — enrollment and aid
2015-16 through 2024-25, spending 2015-16 through 2023-24, SPR 2018-19 and
2021-22 through 2024-25), the draft district-type classifier, and full
validation (`scripts/validation/validate_full_load.py`, which writes
`data/audit/full_load_validation.json`). This is the one to run before citing
any multi-year number; `run_recent_slice.py` stays as the fast single-year
path for quick iteration.

To reset and rebuild the full history from a clean schema:

```bash
docker exec -i njfo_db psql -U njfo -d njfo -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
./.venv/Scripts/python.exe scripts/run_full_load.py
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

## Expected row counts after the full historical load

Verified 2026-11-27 against a clean `docker compose down -v` rebuild (see
`data/audit/full_load_validation.json` for the full report):

| Table | Years | Rows |
| --- | --- | --- |
| `district` (all districts ever seen) | — | 709 |
| `enrollment` | FY2016-FY2025 (school_year 2016-2025) | 666-675/year |
| `state_aid` (districts with a record) | FY2016-FY2025 | 577-596/year (5,202-8,078 category cells/year) |
| `spending` | FY2016-FY2024 | 670-675/year |
| `assessment_math_grade` | 2019, 2022, 2023, 2024, 2025 | 3,289-3,312/year |

Zero duplicate keys on every table. Every aid, spending, and 2019-20+
enrollment year reconciles with zero mismatches against an independent
re-read of its source workbook (not just a second database query). The
2015-16 through 2018-19 enrollment years are not independently re-verified
by this validator (see `enrollment_school_level_years_not_independently_reverified`
in its JSON output) — they reuse the already-proven generic parser from
`scripts/audit_coverage.py`.

Every TGES spending workbook checked (all 9 fiscal years) lists charter
schools under their geographic host county rather than the charter
pseudo-county 80 used elsewhere; `scripts/loaders/common.py`'s
`resolve_district_code()` redirects those rows (83-89/year, 698 total across
FY2016-FY2023, plus 86 in FY2024) to the charter's real code rather than
silently creating a bogus regular-county entry. See `docs/decisions.md` for
how this was found.

## Run the four required saved SQL queries

```bash
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/01_county_year_aid_summary.sql
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/02_year_over_year_aid.sql
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/03_cohort_eligibility_cte.sql
docker exec -i njfo_db psql -U njfo -d njfo -f /dev/stdin < db/queries/04_aid_enrollment_full_outer.sql
```

Saved tab-separated result rows from the last run are under
`data/audit/query_output/`, against the full historical load; regenerate them
with `./.venv/Scripts/python.exe -m scripts.refresh_query_outputs`. Query 2
(LAG/RANK consecutive-year) shows real
changes now that multiple aid years are loaded (e.g. district `07-0680`
FY2017: $31,317.52 vs. $30,110.57 the prior year, ranked #1 statewide that
year). The FY2016 source was projected, so that comparison is descriptive.

## Entity-relationship diagram

`db/er_diagram.md` (Mermaid; renders directly on GitHub and in most Markdown
viewers).

## Validate

```bash
./.venv/Scripts/python.exe scripts/validation/validate_recent_slice.py   # fast path, 2024-25/FY2025 only
./.venv/Scripts/python.exe scripts/validation/validate_full_load.py     # full history
```

The recent-slice validator writes `data/audit/recent_slice_validation.json`:
row counts, duplicate-key checks, suppression-reason counts, an independent
aid-category sum check against the source workbook, and three hand-traced
districts.

The full-load validator writes `data/audit/full_load_validation.json`: row
counts and duplicate keys by year, suppression counts by year, unmatched
district keys for every enrollment/aid year pair, independent source-total
reconciliation for every loaded aid/spending year and the District-sheet
enrollment years, a `v_district_year` one-row-per-district-year check, the
canonical-aid-version ambiguity check, and a NULL-ranking sanity check on
`v_aid_year_over_year`. Both exit 1 and print every failure if any contract
is violated.

## Analysis phase: district types, cohort, EDA

Reads from an already-loaded database (run `scripts/run_full_load.py` first;
this phase never touches ingestion). One command regenerates everything:

```bash
./.venv/Scripts/python.exe analysis/run_analysis.py
```

In order: applies migrations (including `003_district_type_history.sql`,
`004_cohort_eligibility_view.sql`, and the later grade-pattern migration
`005_reported_test_grades.sql`),
fills in any unverified `district_type` with the draft heuristic (safe to
rerun -- it skips any row already `type_verified = TRUE`), runs official
district-type verification, the cohort threshold assessment and exclusion
audit, the feature-availability/retrospective-lag check, and the four
exploratory figures, and the fixed-district funding summary.

**District-type verification** (`analysis/district_types.py`): source is
NJDOE's own Taxpayers' Guide to Education Spending "CSG1.CSV" district-group
file, held in five editions (2018, 2020, 2022, 2024, 2025 -- see
`data/manifest.csv` for URL/publication-date/hash of each). Keyed by county
name + district number, not district name; combined with the already-proven
`county_map()` this gives an exact code, no fuzzy matching anywhere. Every
edition files charters under their geographic host county (the same bug
class found in the TGES spending files during the historical-load phase);
the same `resolve_district_code()` redirect fixes it here too. Result:
**670/709 districts matched and written as `type_verified = TRUE`** (99
charter, 21 county_vocational, 542 regular_operating, 8 special_services);
**39 left explicitly unverified** (9 charters that closed in 2016/2017,
before every held edition; 10 educational-services commissions; 3 jointure
commissions; 1 state-run school; 16 small shore/sending municipalities with
no independent per-pupil operating cost). Zero type changes detected for any
code across the 5 editions it appears in. Full report:
`data/audit/district_type_verification.json`.

**Cohort definition** (`analysis/cohort.py`): frozen rule (>=50% of
reported grade-3-8 rows observed, >=100 observed valid scores, officially
verified regular-operating only) assessed on development years 2019/2022/
2023 only -- the full sensitivity grid is in
`data/audit/cohort_threshold_sensitivity.json`. The grid shows grade-coverage
share is the dominant driver of selection bias (mean low-income falls from
~25% to ~20% as the share floor rises from 0 to 1.0; the min-valid-scores
floor moves it much less), which is why the 50%/100 rule is not simply "the
strictest cleanest rule" -- see `docs/decisions.md` for the frozen
reasoning. The frozen analysis table has one row per district-year with an
eligibility flag: 2,976 rows total, 2,264 eligible, and zero duplicate
`(district_code, school_year)` pairs. It is
`data/audit/analysis_dataset.csv`. The per-year exclusion audit
(`data/audit/cohort_exclusion_audit.json`) shows the inclusive cohort has a
higher mean low-income share and a lower mean outcome than the
all-grades-observed subset in **every one of the 5 loaded years**, not only
2025.

**Feature availability** (`analysis/features.py`): states source table/year/
publication timing for every proposed predictor and actually verifies
(against live rows, not the view's comment) that `spending_per_pupil_prior_year`
in `v_district_year` has `fiscal_year = school_year - 1`. It also checks the
exported `aid_per_pupil_prior_year` against the preceding fiscal year. These
are accounting-year checks, not proof of publication before an assessment:
FY2024 audited spending was released after spring 2025 testing. Report:
`data/audit/feature_availability.json`.

**Figures** (`analysis/eda.py`, all in `output/figures/`): source/target
coverage by year; aid-per-pupil trend (NOMINAL dollars only -- no validated
CPI series was available to this phase, stated rather than faked); 2023
math outcome vs. low-income share colored by cohort inclusion; math outcome
distribution by verified district type.

**Funding results** (`analysis/funding_results.py`): follows the same 539
NJDOE-verified regular operating districts with aid and audited spending in
all fiscal years 2017-2024. It writes
`data/audit/funding_panel_summary.csv`,
`data/audit/funding_paired_change.json`, and
`output/figures/funding_matched_panel_nominal.png`. All amounts are nominal;
the aid and spending measures use different enrollment denominators and the
aid publication editions vary. The script exits with an error if a district
is missing an intermediate year or if duplicate district-year rows appear.

**Frozen analysis contract**, recorded in `docs/decisions.md`:
population = verified regular-operating districts meeting the frozen
50%/100 rule; target = valid-score-weighted mean of observed grade 3-8 All
Students math cells; features = low-income/English-learner/disability %
(same-year, retrospective), enrollment (same-year fall count), aid and
spending per pupil (prior fiscal year), and the reported grade 3-8 test
pattern (retrospective grade-mix adjustment). The model outputs include an
all-six-reported-grades sensitivity alongside the primary cohort. Split =
train 2019/2022/2023, confirm 2024, then evaluate 2025 with the fixed
configuration. Earlier source audits examined 2025 aggregate coverage; the
model configuration was selected using development years only.

## Models and local dashboard

The retrospective modeling code lives in `modeling/`, separately from the
database loaders in `scripts/`. It uses the frozen `data/audit/analysis_dataset.csv`
created by `analysis/run_analysis.py`. The dashboard API serves small saved
analysis files; PostgreSQL remains the graded, reproducible source database.
The submission ZIP already contains the read-only analysis snapshots. To run
the dashboard after extracting the ZIP, create a Python 3.13 environment,
install `requirements.txt`, and start the API from the extracted project root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8765
```

To regenerate the saved data and figures from the full historical PostgreSQL
load, run:

```powershell
.\.venv\Scripts\python.exe analysis/run_analysis.py
.\.venv\Scripts\python.exe -m analysis.build_snapshot
.\.venv\Scripts\python.exe -m modeling.run_models
.\.venv\Scripts\python.exe -m modeling.validate_results
.\.venv\Scripts\python.exe -m modeling.censoring_bounds
```

The ZIP excludes the original NJDOE workbooks because they are large. Their
original names, source pages, file sizes, and checksums are recorded in
`data/manifest.csv` and `data/extracted_manifest.csv`; place the downloaded
files in the paths described by `data/README.md` before rebuilding PostgreSQL.
Then run `./.venv/Scripts/python.exe scripts/extract_raw_archives.py` and
`./.venv/Scripts/python.exe scripts/verify_manifests.py`. The latter must
report zero problems before loading.

Open `http://127.0.0.1:8765/`. The dashboard uses a small local HTML/CSS/
JavaScript client so a Node build is not required. Its API endpoints include
`/health`, `/api/summary`, `/api/districts`, `/api/districts/{code}`,
`/api/peers/{code}`, `/api/models`, and `/api/scenario/{code}`. The scenario
shows only an illustrative change to an at-risk weight component using the
FY2026 EAR's **recommended** elementary base amount; it is not an official
adequacy budget, equalization aid, or aid forecast.

The model comparison, grouped development CV, one-year confirmation, held-out
2025 results, paired bootstrap intervals, error slices, sensitivities, and
K-means evidence are under `output/modeling/`. `validation.json` should show
`"validation_passed": true`. The context models use same-year SPR need and
grade-pattern information, so the analysis is retrospective and associational.
The prior-outcome reference uses more information than the context models.
Peer suggestions are ranked within each K-means group by distance on the
saved, standardized clustering features, including student-need shares.
`censoring_bounds_2025.json` records the fixed-test-cohort check for reported
`<10%` cells with valid-score counts.

The parser regression test runs with
`./.venv/Scripts/python.exe -m unittest discover -s tests -v`.

## Public dashboard deployment

`hosting/build_static.py` builds a static copy of the dashboard from the saved
analysis and modeling snapshots. It preserves district search, profiles,
math-outcome trends, peer suggestions, the model table, and the illustrative
at-risk weight control. It serves a 2.6 MB read-only JSON snapshot, so the
public site requires neither a live database nor a paid API server. The graded
PostgreSQL database and SQL scripts remain reproducible locally as described
above.

```powershell
.\.venv\Scripts\python.exe -m hosting.build_static
node hosting/verify_static.mjs
.\.venv\Scripts\python.exe -m http.server 8766 --directory site
```

Open `http://127.0.0.1:8766/` to preview the static build. The deployment
workflow is `.github/workflows/pages.yml`. To publish it on GitHub Pages, set
the repository's **Settings → Pages → Build and deployment → Source** to
**GitHub Actions**, then push `main` or run the **Publish dashboard** workflow.
The workflow rebuilds and checks the snapshot before uploading the `site/`
artifact. `site/` is generated and is not committed. The public URL must be
checked after deployment before it is cited as live in the report. The
GitHub Pages workflow completed successfully on 2026-12-08, and the public
dashboard was opened at [New Jersey School Funding Observatory](https://ahmadiabubaker.github.io/nj-school-funding-observatory/).
The account's stale custom-domain setting was removed from its user-site
Pages configuration before this URL worked.

If Git operations are blocked in an assistant sandbox, run the checked-in
`hosting/publish.ps1` from a normal PowerShell terminal after `gh auth login
-h github.com`. It stages this release's files, commits them under your Git
identity, pushes `main`, configures the Pages workflow source, and starts the
**Publish dashboard** workflow. This requires administrator access to the
repository. Check the workflow result and public page before citing the URL.

## What this project never does

- Never writes to or overwrites anything under `data/raw/`. Loaders only
  read from there; parsed output lives in the database.
- The API never parses source workbooks or trains models on a request; it
  serves precomputed, read-only snapshot files.
- No secrets in the repository. `.env` is gitignored; `.env.example` has
  placeholder values only.
