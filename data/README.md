# Data inventory and ingestion notes

Updated 2026-12-05. `manifest.csv` records 47 raw files with original names, source pages, byte sizes, and SHA-256 checksums. The 25 ZIP archives are expanded into `files/` folders beside each archive; `extracted_manifest.csv` records 279 extracted members with original member paths and checksums. Archives stay in place. Parsers never overwrite `data/raw/`.

## What is here

| School year | School detail | School layout | District detail | District layout |
| --- | --- | --- | --- | --- |
| 2018-19 | present | present | present | present |
| 2021-22 | — | — | present | present |
| 2022-23 | — | — | present | present |
| 2023-24 | — | — | present | present |
| 2024-25 | present | present | present | present |

The five district/state workbooks cover the 2019, 2022, and 2023 development years, the 2024 confirmation year, and the 2025 test year. The district/state workbooks are the primary source for district comparisons.

The other raw sources now present are:

- Ten Fall Enrollment ZIP files, 2015-16 through 2024-25, from the [NJDOE enrollment page](https://www.nj.gov/education/doedata/enr/).
- Ten State Aid ZIP files for the same years from the [NJDOE aid page](https://www.nj.gov/education/stateaid/).
- Three Taxpayers' Guide ZIP archives (2018, 2020, 2022) and three later audited detail workbooks, from the [NJDOE spending page](https://www.nj.gov/education/guide/). The audited detail files cover 2015-16 through 2023-24; their year mapping is documented in [the evaluation](../docs/data_evaluation.md).
- The FY2026 Educational Adequacy Report and Appendix B workbook, available from the [aid page](https://www.nj.gov/education/stateaid/).
- The 2024 and 2025 Taxpayers' Guide classification ZIPs and the 2025 district index, recorded in `manifest.csv`. The code-keyed `CSG1.CSV` files verify district operating type.

## Where to read the extracted files

- Enrollment: `data/raw/enrollment/<school-year>/files/*.xlsx` — one workbook per year.
- State aid: `data/raw/state_aid/<school-year>/files/` — district details, county summaries, and supplemental files. Select the district detail Excel workbook for ingestion; its filename changes by year. For example, 2024-25 uses `FY25 GBM District Details Rev.xlsx`.
- Older Taxpayers' Guide editions: `data/raw/tges/<edition-year>/files/CSG*.CSV` and companion files. The three later audited detail workbooks were downloaded directly and sit beside their edition year in `data/raw/tges/`.
- District outcomes: `data/raw/spr/<school-year>/spr_<school-year>_district_state_detail.xlsx`, with the matching district layout and reference guide where available.
- District types: `data/raw/district_type/<edition-year>/files/CSG1.CSV`, extracted from the 2024/2025 classification ZIPs. Earlier editions are in the Taxpayers' Guide `files/` directories.

The extraction preserves the original file bytes. It flattens archive wrapper directories only because each archive has unique member basenames; `extracted_manifest.csv` keeps the full member path for provenance.

## Rebuild from the submission ZIP

The ZIP includes validated analysis snapshots so the dashboard runs without a database. A full PostgreSQL rebuild needs the NJDOE source files, which are not bundled because of their size. For each row of `data/manifest.csv`, open its `source_page`, download the file named in `original_name`, and place it at the listed `path`. Most original extension downloads did not preserve a direct URL; do not guess one. The two district-type ZIPs have direct links in the manifest. After placing archives, run `python scripts/extract_raw_archives.py`, then `python scripts/verify_manifests.py`. Verification must report zero problems before loading the database. The manifest hashes let a reader confirm that the exact files match this analysis.

Run the full pipeline in the root README: `scripts/run_full_load.py`, `analysis/run_analysis.py`, `analysis/build_snapshot.py`, `modeling/run_models.py`, and `modeling/validate_results.py`. The model never changes `data/raw/`.

## Data rules to settle before ingestion

- Store the school year as the **ending calendar year**: `2024-25` becomes `2025`. Keep fiscal-year and guide-edition labels separately.
- Keep county and district codes as text so leading zeros survive. Build an explicit district-code crosswalk where codes change.
- Treat suppressed cells such as `*` and `N` as missing values with a reason flag, never as zero.
- The manifest records source pages for all files and direct URLs where independently verified. The remaining direct-URL fields are blank; use the listed official source page and filename.
- Do not assume school-level rows can be summed into district outcome rates. Use the district/state workbook as the authoritative district source and verify 2019 comparability before modeling.

The local manifest check covers all 47 raw and 279 extracted files. [The source-file evaluation](../docs/data_evaluation.md) documents year coverage, spending mappings, aid-category reconciliation, suppression, and district joins. Saved full-load validation and model results are in `data/audit/` and `output/modeling/`.
