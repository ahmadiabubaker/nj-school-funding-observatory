"""Load 2024-25 district enrollment (school_year=2025).

Rule (docs/data_evaluation.md #2): for 2019-20 onward, use the District
worksheet's Total Enrollment column directly; no District Total filter needed
(that rule is only for 2015-16 through 2018-19 files).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, RAW, key,
)

SCHOOL_YEAR = 2025
SOURCE_PATH = RAW / "enrollment" / "2024-25" / "files" / "enrollment_2425.xlsx"


def main() -> int:
    conn = connect()
    try:
        source_file_id = register_source_file(
            conn, SOURCE_PATH, source_label="enrollment",
            publication_label="2024-25", school_year_end=SCHOOL_YEAR,
            notes="District worksheet, Total Enrollment column.",
        )
        load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)

        wb = load_workbook(SOURCE_PATH, read_only=True, data_only=True)
        ws = wb["District"]

        rows_read = 0
        rows_selected = 0
        rows_rejected = 0
        rows_loaded = 0

        # Idempotent: clear this source file's prior enrollment rows first.
        conn.execute("DELETE FROM enrollment WHERE source_file_id = %s", (source_file_id,))

        for row in ws.iter_rows(min_row=4, values_only=True):
            rows_read += 1
            county_code, county_name, district_code_raw, district_name, total_enrollment = row[0:5]
            district_code = key(county_code, district_code_raw)
            if district_code is None:
                rows_rejected += 1
                continue
            if total_enrollment is None:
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
                (district_code, SCHOOL_YEAR, float(total_enrollment), source_file_id, load_run_id),
            )
            rows_loaded += 1

        wb.close()
        finish_load_run(conn, load_run_id, rows_read, rows_selected, rows_rejected, rows_loaded)
        conn.commit()
        print(f"enrollment {SCHOOL_YEAR}: read={rows_read} selected={rows_selected} "
              f"rejected={rows_rejected} loaded={rows_loaded}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
