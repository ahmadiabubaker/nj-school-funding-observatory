# Data inventory and ingestion notes

Updated 2026-11-27. `manifest.csv` records all 44 raw files, including 39 copied from Downloads, with their original filenames, source pages, byte sizes, and SHA-256 checksums. The 23 ZIP archives are expanded into `files/` folders beside each archive; `extracted_manifest.csv` records all 211 extracted files, their original member paths, sizes, CRC values, and checksums. Archives and Downloads copies remain in place. Parsers should write cleaned outputs under `data/interim/` and never overwrite `data/raw/`.

## What is here

| School year | School detail | School layout | District detail | District layout |
| --- | --- | --- | --- | --- |
| 2018-19 | present | present | present | present |
| 2021-22 | — | — | present | present |
| 2022-23 | — | — | present | present |
| 2023-24 | — | — | present | present |
| 2024-25 | present | present | present | present |

The five district/state workbooks cover the proposed 2019, 2022, and 2023 training years, 2024 tuning year, and 2025 test year. Reference guides for 2018-19 and 2024-25 are present. School-level workbooks were uploaded earlier for 2018-19 and 2024-25, but the district/state workbooks are the primary source for district comparisons.

The other raw sources now present are:

- Ten Fall Enrollment ZIP files, 2015-16 through 2024-25, from the [NJDOE enrollment page](https://www.nj.gov/education/doedata/enr/).
- Ten State Aid ZIP files for the same years from the [NJDOE aid page](https://www.nj.gov/education/stateaid/).
- Three Taxpayers' Guide ZIP archives (2018, 2020, 2022) and three later audited detail workbooks, from the [NJDOE spending page](https://www.nj.gov/education/guide/). The audited detail files cover 2015-16 through 2023-24; their year mapping is documented in [the evaluation](../docs/data_evaluation.md).
- The FY2026 Educational Adequacy Report and Appendix B workbook, available from the [aid page](https://www.nj.gov/education/stateaid/).

## Where to read the extracted files

- Enrollment: `data/raw/enrollment/<school-year>/files/*.xlsx` — one workbook per year.
- State aid: `data/raw/state_aid/<school-year>/files/` — district details, county summaries, and supplemental files. Select the district detail Excel workbook for ingestion; its filename changes by year. For example, 2024-25 uses `FY25 GBM District Details Rev.xlsx`.
- Older Taxpayers' Guide editions: `data/raw/tges/<edition-year>/files/CSG*.CSV` and companion files. The three later audited detail workbooks were downloaded directly and sit beside their edition year in `data/raw/tges/`.
- District outcomes: `data/raw/spr/<school-year>/spr_<school-year>_district_state_detail.xlsx`, with the matching district layout and reference guide where available.

The extraction preserves the original file bytes. It flattens archive wrapper directories only because each archive has unique member basenames; `extracted_manifest.csv` keeps the full member path for provenance.

For the Nov 30 interim report, parse and validate one complete recent-year slice (district performance, enrollment, aid, and spending), then load it into the initial schema. After that, expand the parsers across the historical files for the Dec 8 modeling and evaluation work.

## Data rules to settle before ingestion

- Store the school year as the **ending calendar year**: `2024-25` becomes `2025`. Keep fiscal-year and guide-edition labels separately.
- Keep county and district codes as text so leading zeros survive. Build an explicit district-code crosswalk where codes change.
- Treat suppressed cells such as `*` and `N` as missing values with a reason flag, never as zero.
- The manifest records source pages but not exact direct download URLs, because the extension's inventory listed those only as “Download.” Fill direct URLs when they can be verified; do not infer them from filenames.
- Do not assume school-level rows can be summed into district outcome rates. Use the district/state workbook as the authoritative district source and verify 2019 comparability before modeling.

The file inventory confirms that the listed files exist and that copied bytes match their Downloads originals. [The source-file evaluation](../docs/data_evaluation.md) measures year coverage, audited spending mappings, aid-category reconciliation, outcome suppression, and preliminary district joins. Final feature validity and database row counts still need to be checked during ingestion.
