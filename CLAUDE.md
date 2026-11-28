# CS 210 — NJ School Funding Observatory

Project state for a fresh session. Written 2026-11-27 from the plan-review session
(`b53a6171`), so no one has to resume that 976 KB transcript to get context.

## Deadlines

- **Nov 30** — interim PDF + supporting code/schema ZIP.
- **Dec 8** — final 6-8 page report, project ZIP, README. Each of the two students
  (Abubaker Ahmadi, Sohaila Elkhateeb) also submits an individual contribution and
  peer-assessment PDF.

## What exists

- `docs/project_plan.md` — build and delivery plan, revised twice, currently v2.
- `docs/data_evaluation.md` — source audit, including per-file ingestion rules with
  exact sheet names, header-row offsets and cross-year column renames.
- `docs/decisions.md` — dated decision log with evidence. Keep appending to it; it is
  the authoritative record of what has actually been built and checked, more current
  than this file's prose.
- `docs/external_plan_review_prompt.md` — the prompt used for the plan review.
- `scripts/audit_*.py` (5 scripts) + `data/audit/*.json` — reproducible source audit.
  Stdlib only, reading XLSX through `scripts/xlsx_stream.py`.
- `data/manifest.csv` (44 raw files, SHA-256) and `data/extracted_manifest.csv`
  (211 extracted members). `data/raw/` holds spr, enrollment, state_aid, tges, ear.
- **A real PostgreSQL database**, pinned Python 3.13 venv with `requirements.txt`,
  `docker-compose.yml`, `db/migrations/001_init.sql` + `002_core_views.sql` (schema,
  constraints, 4 views), `db/er_diagram.md`, source loaders under `scripts/loaders/`
  for every source and year listed below plus a draft (explicitly unverified)
  district-type classifier, two orchestrators (`scripts/run_recent_slice.py` for the
  fast single-year path, `scripts/run_full_load.py` for everything), and two
  validators that exit nonzero on a failed contract
  (`scripts/validation/validate_recent_slice.py`, `validate_full_load.py`).
- **Full historical load, not just the first slice**: enrollment and state aid
  2015-16 through 2024-25 (FY2016-FY2025), audited spending 2015-16 through 2023-24
  (FY2016-FY2024), SPR for 2018-19, 2021-22, 2022-23, 2023-24, 2024-25. A clean
  `docker compose down -v` → up → `scripts/run_full_load.py` rebuild from empty
  passes with `validation_passed: true` — zero duplicate keys anywhere, and every
  aid/spending year plus the 2019-20+ enrollment years independently reconcile
  against their source workbooks with zero mismatches. `district` totals 709 rows.
  See `docs/decisions.md` for exact per-year counts and the real bugs found and
  fixed along the way (list below).
- All 4 required SQL queries saved with real executed output under
  `data/audit/query_output/`, now against the full multi-year load — query 2
  (LAG/RANK) shows real year-over-year aid changes, not the earlier single-year
  placeholder.
- Git repository initialized at the project root, no commit yet (left for the
  students to make themselves).

## Bugs found and fixed across three review/extension rounds — read before touching loaders or views

In rough chronological order (see `docs/decisions.md` for full detail on each):
a stray editor-extension token breaking `load_spr_2025.py`'s syntax; a
transaction-nesting bug in the migration applier; `v_aid_per_pupil` zero-filling
missing aid instead of leaving it NULL; `v_district_year` joining spending to the
wrong (same, not prior) fiscal year; a hardcoded six-grade denominator in the
cohort-eligibility query; a `COUNT(*)`/`AVG()` mismatch in the county aid-summary
query; a partial-commit risk in the spending loader's conflict path; an unordered
`LIMIT 1` tie-break in `v_aid_canonical_version`; **every TGES spending workbook
checked (9 fiscal years) listing charter schools under their geographic host
county instead of pseudo-county 80**, silently misattributing 83-89 charter
rows/year including the already-reviewed FY2024 baseline (fixed via
`resolve_district_code()` in `common.py`, whose reference must union every
enrollment year, not just one, to catch charters that closed before the most
recent year); a merged multi-row header in the 2015-16/2016-17 aid workbooks that
collapsed several real aid categories onto one `category_id`; and a Postgres
`NULLS FIRST`-by-default bug that ranked districts with no aid record as having
the state's highest aid per pupil. The density of real bugs found at every single
review pass is itself a signal: verify new years/sources against their own
sources independently before trusting a loader "probably works the same as last
time."

## Analysis phase: district types verified, cohort frozen, EDA done

One command regenerates all of it, against an already-loaded database:
`.venv/Scripts/python.exe analysis/run_analysis.py` (run `scripts/run_full_load.py`
first if starting from empty; this phase never touches ingestion). New code
lives under `analysis/` (`district_types.py`, `cohort.py`, `features.py`,
`eda.py`, `run_analysis.py`) — `scripts/` stays ingestion/validation only.

- **District types verified** against NJDOE's own TGES "CSG1.CSV" district-group
  file (5 editions: 2018/2020/2022/2024/2025, code-keyed by county+district
  number, never by name; provenance in `data/manifest.csv`). **670/709 districts
  now `type_verified = TRUE`**; 39 explicitly left unverified (9 charters that
  closed in 2016/2017 before every held edition, 10 ed-services commissions, 3
  jointure commissions, 1 state-run school, 16 small shore/sending towns).
  `scripts/loaders/classify_district_types_draft.py` is now safe to rerun any
  time — it skips rows already `type_verified = TRUE`, so it can never clobber
  the verified result. New additive table `district_type_history` (migration
  `003`) holds the per-edition evidence trail; zero genuine type changes found
  across any code present in multiple editions.
- **Cohort rule frozen**: verified regular-operating, ≥50% of reported grade
  3-8 rows observed, ≥100 observed valid scores — chosen from a full
  sensitivity grid run on 2019/2022/2023 only (never 2024/2025), recorded in
  `docs/decisions.md`. New view `v_cohort_eligibility` (migration `004`);
  migration `005` adds the exact reported test-grade pattern. Frozen analysis
  table: `data/audit/analysis_dataset.csv`, 2,976 district-year rows with an
  eligibility flag (2,253 eligible), zero duplicates, every eligible row
  independently confirmed `type_verified=TRUE`.
- **Exclusion audit** (`data/audit/cohort_exclusion_audit.json`) shows the
  inclusive cohort has higher mean low-income and lower mean outcome than its
  own complete-grade subset in **every one of the 5 loaded years**, not just
  2025 — extends what `scripts/audit_cohort_bias.py` found for 2025 alone.
- **Feature availability + retrospective framing**
  (`data/audit/feature_availability.json`): verified directly against live rows
  (not assumed from a comment) that prior-year spending and the exported
  prior-year aid per pupil have the intended accounting-year lag. Audited
  spending can be published after the outcome assessment, so the analysis
  remains retrospective. The exported test-grade pattern supports adjustment
  for grade mix and a six-grade sensitivity. Grade-span differences and
  Algebra I displacement remain limitations; no causal funding claim is made.
- **4 figures** in `output/figures/`, nominal dollars only (no CPI series was
  validated this phase — stated plainly rather than faked).
- Full clean-rebuild acceptance test run twice (mid-development and from a
  final `docker compose down -v` reset), byte-identical both times.

## What does not exist yet

No `api/` or `web/` implementation (empty placeholder directories). No model
has been trained (Ridge/tree/forest/K-means are all the next phase). The
2015-16 through 2018-19 enrollment years are not independently re-verified by
`validate_full_load.py` (flagged explicitly in its JSON output, not silently
assumed correct) — they reuse the already-proven generic parser from
`scripts/audit_coverage.py` rather than being re-summed a second time.

## Environment facts, verified 2026-11-27

- `python` on PATH is msys2 **3.12.12** (`C:\msys64\ucrt64\bin\python.exe`) with
  **no third-party packages and no pip**. The audit scripts run here because they
  are stdlib only.
- The pinned project interpreter is **3.13.7**, isolated in `.venv/` (created via
  `C:\Users\abuba\AppData\Local\Programs\Python\Python313\python.exe`, also reachable
  as `py -3.13`), with `requirements.txt` installed including `psycopg[binary]==3.2.3`.
  Do not use the bare 3.13 system install or msys2 python for this project — use
  `.venv/Scripts/python.exe`.
- Docker Desktop must actually be running (`docker ps` succeeding, not just
  `docker --version`) before anything in `db/` or `scripts/loaders/` will work.
- Also absent from the venv: lightgbm, statsmodels, geopandas/shapely — install
  if/when those phases need them. `scripts/__pycache__` was cleared of stale
  cpython-312/313 artifacts when the venv was pinned.

## Conventions already decided

- School year is stored as the **ending calendar year**: `2024-25` becomes `2025`.
  Fiscal-year and guide-edition labels are kept separately.
- County and district codes are **text**, so leading zeros survive. Valid county
  codes are 01-41 plus 80 (charter pseudo-county) — `scripts/loaders/common.py`'s
  `key()` enforces this; narrowing it back to 1-41 silently drops all charters.
- Suppressed cells (`*`, `N`) are missing with a reason flag, never zero.
- Parsers write to `data/interim/` and never overwrite `data/raw/`.
- Model split: train 2019 / 2022 / 2023, tune 2024, **evaluate 2025 once**. Primary
  cohort is the observed-grade math cohort; complete reported grades is a sensitivity.
- Never describe a coefficient or tree importance as a funding effect. The adequacy
  scenario is a labeled illustrative FY2026 EAR sensitivity, never official
  equalization aid or actual local fair share.
- Do not invent or backdate Git history, and do not claim either student completed
  work they have not done.
