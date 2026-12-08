# New Jersey School Funding Observatory — interim supporting files

Abubaker Ahmadi (aa4095) and Sohaila Elkhateeb (sse64)  
CS 210, Fall 2026 — November 30, 2026

This ZIP contains the implementation completed for the interim report. It includes the PostgreSQL schema and migrations, four SQL queries with saved results, source ingestion and validation scripts, analysis code, audit outputs, four figures, and source manifests. `db/er_diagram.md` describes table relationships. `docs/decisions.md` records data and design decisions.

## Contents

- `db/migrations/`: PostgreSQL schema and analytical views.
- `db/queries/`: four executed SQL examples.
- `scripts/`: ingestion, source audits, and database validation.
- `analysis/`: official district-type verification, cohort selection, feature extraction, and exploratory figures.
- `data/audit/`: validation JSON, query output, the analysis dataset, and other reproducible audit results.
- `output/figures/`: four exploratory figures.
- `data/manifest.csv` and `data/extracted_manifest.csv`: provenance for the downloaded source files.
- `docs/data_evaluation.md` and `docs/decisions.md`: source findings and documented choices.

## Rebuild

Use Python 3.13 and Docker Desktop with its engine running. From the extracted ZIP's root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d
.\.venv\Scripts\python.exe scripts/run_full_load.py
.\.venv\Scripts\python.exe analysis/run_analysis.py
```

The loaders need the NJDOE workbooks under `data/raw/` in the paths documented in `data/README.md`. The raw workbooks are omitted from this submission ZIP because of their size; the manifests identify them and the NJDOE source pages. The saved audit outputs and figures are included so the interim results can be inspected without downloading them first.

The full-load validator's saved result is `data/audit/full_load_validation.json`; its `validation_passed` field is `true`. The 2025 model evaluation, K-means groups, and dashboard are still in progress. This ZIP contains no trained model or claimed ML performance result.
