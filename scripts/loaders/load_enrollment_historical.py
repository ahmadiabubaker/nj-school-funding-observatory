"""Load district enrollment for 2015-16 through 2023-24 (school_year 2016-2024).

2024-25 (school_year=2025) is loaded separately by load_enrollment_2025.py.

Two layouts (docs/data_evaluation.md #2), verified against the actual
workbooks, not assumed:

- 2019-20 through 2023-24 have a dedicated "District" worksheet with a
  direct "Total Enrollment" column -- identical layout to the already-loaded
  2024-25 file (header row 3, data from row 4, columns County Code/County
  Name/District Code/District Name/Total Enrollment at indices 0-4).
- 2015-16 through 2018-19 are single-sheet school-level exports with no
  "District" worksheet. The district total must be read from the one row
  per district with School_Name = "District Total", PRGCODE = "55", and
  Grade_Level = "TOTAL" (case-insensitive) -- summing all rows would count
  school detail and subtotals multiple times. Header row position and exact
  column names vary by year, so this reuses the generic header finder
  (find_header/col/cell) already proven against these exact files in
  scripts/audit_coverage.py, rather than re-deriving column positions.
  Deliberately uses this project's own key()/num()/norm() (county 01-41 and
  80 charter) instead of audit_coverage's narrower 1-41-only key().
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.audit_coverage import find_header, col, cell
from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, key, num, RAW,
)

# year label -> school_year (ending calendar year)
DISTRICT_SHEET_YEARS = {
    "2019-20": 2020, "2020-21": 2021, "2021-22": 2022, "2022-23": 2023, "2023-24": 2024,
}
SCHOOL_LEVEL_YEARS = {
    "2015-16": 2016, "2016-17": 2017, "2017-18": 2018, "2018-19": 2019,
}


def load_district_sheet_year(conn, year: str, school_year: int) -> tuple[int, int, int, int]:
    path = next((RAW / "enrollment" / year / "files").glob("*.xlsx"))
    source_file_id = register_source_file(
        conn, path, source_label="enrollment",
        publication_label=year, school_year_end=school_year,
        notes="District worksheet, Total Enrollment column (same layout as 2024-25).",
    )
    load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)

    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["District"]

    conn.execute("DELETE FROM enrollment WHERE source_file_id = %s", (source_file_id,))

    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    for row in ws.iter_rows(min_row=4, values_only=True):
        rows_read += 1
        county_code, county_name, district_code_raw, district_name, total_enrollment = row[0:5]
        district_code = key(county_code, district_code_raw)
        if district_code is None or total_enrollment is None:
            rows_rejected += 1
            continue
        rows_selected += 1
        upsert_district(conn, district_code, district_name, str(county_code).zfill(2),
                         county_name, source_file_id)
        conn.execute(
            """
            INSERT INTO enrollment
                (district_code, school_year, total_enrollment, source_file_id, load_run_id)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (district_code, school_year) DO UPDATE SET
                total_enrollment = EXCLUDED.total_enrollment,
                source_file_id = EXCLUDED.source_file_id,
                load_run_id = EXCLUDED.load_run_id
            """,
            (district_code, school_year, float(total_enrollment), source_file_id, load_run_id),
        )
        rows_loaded += 1
    wb.close()

    finish_load_run(conn, load_run_id, rows_read, rows_selected, rows_rejected, rows_loaded)
    return rows_read, rows_selected, rows_rejected, rows_loaded


def load_school_level_year(conn, year: str, school_year: int) -> tuple[int, int, int, int]:
    path = next((RAW / "enrollment" / year / "files").glob("*.xlsx"))
    source_file_id = register_source_file(
        conn, path, source_label="enrollment",
        publication_label=year, school_year_end=school_year,
        notes="School-level export; district total is the School_Name='District Total', "
              "PRGCODE=55, Grade_Level=TOTAL row.",
    )
    load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)

    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    first_rows = list(ws.iter_rows(max_row=4, values_only=True))
    header_row, names = find_header(first_rows, ("county", "dist"))

    ci = col(names, "countyid", "county_id")
    di = col(names, "distid", "dist_id")
    ni = col(names, "leaname", "districtname", "district_name")
    school_name_i = col(names, "schoolname", "school_name")
    program_i = col(names, "prgcode")
    grade_i = col(names, "gradelevel", "grade_level")
    total_i = col(names, "rowtotal", "row_total")

    conn.execute("DELETE FROM enrollment WHERE source_file_id = %s", (source_file_id,))

    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        rows_read += 1
        county_code, district_code_raw = cell(row, ci), cell(row, di)
        district_code = key(county_code, district_code_raw)
        if district_code is None:
            rows_rejected += 1
            continue
        if (str(cell(row, school_name_i) or "").strip().lower() != "district total"
                or str(cell(row, grade_i) or "").strip().upper() != "TOTAL"
                or str(cell(row, program_i) or "").strip() != "55"):
            continue  # not the one district-total row -- not an error, just not selected
        total_enrollment = num(cell(row, total_i))
        if total_enrollment is None:
            rows_rejected += 1
            continue
        rows_selected += 1
        district_name = cell(row, ni)
        upsert_district(conn, district_code, district_name, str(county_code).zfill(2),
                         None, source_file_id)
        conn.execute(
            """
            INSERT INTO enrollment
                (district_code, school_year, total_enrollment, source_file_id, load_run_id)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (district_code, school_year) DO UPDATE SET
                total_enrollment = EXCLUDED.total_enrollment,
                source_file_id = EXCLUDED.source_file_id,
                load_run_id = EXCLUDED.load_run_id
            """,
            (district_code, school_year, total_enrollment, source_file_id, load_run_id),
        )
        rows_loaded += 1
    wb.close()

    finish_load_run(conn, load_run_id, rows_read, rows_selected, rows_rejected, rows_loaded)
    return rows_read, rows_selected, rows_rejected, rows_loaded


def main() -> int:
    conn = connect()
    try:
        totals = {"read": 0, "selected": 0, "rejected": 0, "loaded": 0}
        for year, school_year in sorted(DISTRICT_SHEET_YEARS.items()):
            r, s, rj, l = load_district_sheet_year(conn, year, school_year)
            conn.commit()
            print(f"enrollment {year} (school_year={school_year}): "
                  f"read={r} selected={s} rejected={rj} loaded={l}")
            totals["read"] += r; totals["selected"] += s; totals["rejected"] += rj; totals["loaded"] += l

        for year, school_year in sorted(SCHOOL_LEVEL_YEARS.items()):
            r, s, rj, l = load_school_level_year(conn, year, school_year)
            conn.commit()
            print(f"enrollment {year} (school_year={school_year}): "
                  f"read={r} selected={s} rejected={rj} loaded={l}")
            totals["read"] += r; totals["selected"] += s; totals["rejected"] += rj; totals["loaded"] += l

        print(f"enrollment historical totals: {totals}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
