"""Load FY2025 state aid, district detail (fiscal_year=2025).

Category columns are indices 4..12 (9 categories) in this workbook; index 13
is the FY25 K-12 Aid total. Reported zeros are preserved as rows with
is_reported_zero = TRUE (the audit found no blank cells in these slots, so a
zero in this workbook is a reported zero, not a stand-in for missing).

Uses the shared resolve_district_code() (not raw key()) for consistency
with the spending loaders, which found charters mis-filed under their host
county in every TGES file checked; this workbook has zero county-80 rows at
all (confirmed separately -- charter aid is not in this file), so the
resolver is a no-op redirect count here, kept for defense in depth.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, county_map, district_identity_reference, resolve_district_code,
    num, RAW,
)

FISCAL_YEAR = 2025
PUBLICATION_VERSION = "FY25 GBM Rev"
SOURCE_PATH = RAW / "state_aid" / "2024-25" / "files" / "FY25 GBM District Details Rev.xlsx"
HEADER_ROW = 5
CATEGORY_START, CATEGORY_STOP, TOTAL_INDEX = 4, 13, 13


def main() -> int:
    counties = county_map()
    known_regular, charter_by_number = district_identity_reference()
    conn = connect()
    try:
        source_file_id = register_source_file(
            conn, SOURCE_PATH, source_label="state_aid",
            publication_label=PUBLICATION_VERSION, fiscal_year=FISCAL_YEAR,
            notes="District Details sheet, header row 5.",
        )
        load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)

        wb = load_workbook(SOURCE_PATH, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        header = next(ws.iter_rows(min_row=HEADER_ROW, max_row=HEADER_ROW, values_only=True))
        category_labels = [str(h).replace("\n", " ").strip() for h in header[CATEGORY_START:CATEGORY_STOP]]

        category_ids = {}
        for label in category_labels:
            code = (
                label.lower().replace(" ", "_").replace("-", "_")
                .replace("–", "_").replace("__", "_")
            )
            row = conn.execute(
                """
                INSERT INTO aid_category (category_code, category_label)
                VALUES (%s, %s)
                ON CONFLICT (category_code) DO UPDATE SET category_label = EXCLUDED.category_label
                RETURNING category_id
                """,
                (code, label),
            ).fetchone()
            category_ids[label] = row[0]

        conn.execute(
            """
            DELETE FROM state_aid
            WHERE source_file_id = %s
            """,
            (source_file_id,),
        )

        rows_read = rows_selected = rows_rejected = rows_loaded = 0
        redirected_count = 0
        for row in ws.iter_rows(min_row=HEADER_ROW + 1, values_only=True):
            rows_read += 1
            county_name, district_num = row[0], row[1]
            county_code = counties.get(str(county_name or "").lower().replace(" ", ""))
            if county_code is None:
                county_code_norm = __import__("re").sub("[^a-z0-9]", "", str(county_name or "").lower())
                county_code = counties.get(county_code_norm)
            district_code, redirected = resolve_district_code(
                county_code, district_num, known_regular, charter_by_number)
            if district_code is None:
                rows_rejected += 1
                continue
            rows_selected += 1
            redirected_count += redirected
            district_name = row[2]
            if not redirected:
                upsert_district(conn, district_code, district_name, f"{county_code:02d}",
                                 county_name, source_file_id)

            for offset, label in enumerate(category_labels):
                amount = num(row[CATEGORY_START + offset])
                if amount is None:
                    rows_rejected += 1
                    continue
                conn.execute(
                    """
                    INSERT INTO state_aid
                        (district_code, fiscal_year, publication_version, category_id,
                         amount, is_reported_zero, source_file_id, load_run_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (district_code, fiscal_year, publication_version, category_id)
                    DO UPDATE SET amount = EXCLUDED.amount,
                                  is_reported_zero = EXCLUDED.is_reported_zero,
                                  source_file_id = EXCLUDED.source_file_id,
                                  load_run_id = EXCLUDED.load_run_id
                    """,
                    (district_code, FISCAL_YEAR, PUBLICATION_VERSION, category_ids[label],
                     amount, amount == 0, source_file_id, load_run_id),
                )
                rows_loaded += 1

        wb.close()
        finish_load_run(conn, load_run_id, rows_read, rows_selected, rows_rejected, rows_loaded)
        conn.commit()
        print(f"state_aid FY{FISCAL_YEAR}: read={rows_read} districts_selected={rows_selected} "
              f"category_cells_rejected={rows_rejected} category_cells_loaded={rows_loaded} "
              f"charter_host_county_redirects={redirected_count}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
