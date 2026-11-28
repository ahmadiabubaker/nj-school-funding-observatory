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
  constraints, 4 views), `db/er_diagram.md`, 4 source loaders under `scripts/loaders/`
  plus a draft (explicitly unverified) district-type classifier, an orchestrator
  (`scripts/run_recent_slice.py`), and a validator that now exits nonzero on a
  failed contract (`scripts/validation/validate_recent_slice.py`).
- The first vertical slice is loaded and independently validated: 2024-25 enrollment
  and SPR demographics/math (school_year=2025), FY2025 state aid, FY2024 audited
  spending. A clean `docker compose down -v` → up → rebuild reproduced identical
  row counts — see `docs/decisions.md` for the exact numbers and the bugs found and
  fixed along the way (a charter-exclusion bug, a transaction-nesting bug in the
  migration applier, a zero-filled-missing-aid bug and a same-year spending join
  bug in the views, a hardcoded six-grade cohort bug).
- All 4 required SQL queries saved with real executed output under
  `data/audit/query_output/`.
- Git repository initialized at the project root, no commit yet (left for the
  students to make themselves).

## What does not exist yet

No `api/` or `web/` implementation (empty placeholder directories). No figures,
no notebooks, no model artifacts. Loaders cover only the first recent-year slice;
extending every source across all available years is the Dec 1-2 gate in
`docs/project_plan.md`. District-type classification is a draft heuristic only
(`type_verified = FALSE` on every row) — real verification against NJDOE's own
district-type list is still open. Charter aid has no confirmed source (the FY2025
GBM district-detail workbook has zero county-80 rows).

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
