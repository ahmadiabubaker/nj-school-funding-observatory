"""Load state aid for FY2016 through FY2024 (district-detail workbooks for
enrollment years 2015-16 through 2023-24). FY2025 is loaded separately by
load_aid_fy2025.py.

Column layout verified directly against each workbook (not assumed from the
audit JSON alone -- re-checked county/district/name columns and the header
row's actual text for every year before writing this table). Category
column range and total-column index reuse the exact per-year table already
proven correct in scripts/audit_aid_categories.py (zero mismatches above $1
across all years in the source audit):

  year      h  ci di name  start stop total  publication_version
  2015-16   7  0  2   1      4    16   16    "FY16 original"
  2016-17   7  0  2   1      4    18   18    "FY17 original"
  2017-18   5  0  1   2      7    20   20    "FY18 Approp Act"
  2018-19   5  0  1   2      6    13   13    "FY19 Approp Act Revised"
  2019-20   5  0  1   2      6    14   14    "FY20 Revised"
  2020-21   5  0  1   2      6    14   14    "FY21 Revised"
  2021-22   5  0  1   2      4    13   13    "FY22 Revised Aug 2021"
  2022-23   5  0  1   2      4    13   13    "FY23 Revised"
  2023-24   5  0  1   2      4    13   13    "FY24 GBM"

h = header row (1-indexed); data is read from h+1 -- the header row itself
is harmlessly rejected by key() when read as data (county/dist cells are
text labels, not integers). ci/di/name are 0-indexed column positions for
county name, district number, and district name. 2015-16/2016-17 have
district NAME before district NUMBER (name=1, dist=2); every later year has
NUMBER before NAME (dist=1, name=2) -- do not assume one order for all years.

Each fiscal year has exactly one workbook loaded here, so there is no
multi-version ambiguity to resolve within this script; v_aid_canonical_version
and validate_recent_slice.py's canonical_aid_version_check exist for the
general case regardless.

Uses the shared resolve_district_code() rather than raw key() for the same
reason as the spending loaders (see common.py's docstring); every one of
these nine aid workbooks was checked directly and has zero county-80 rows,
so the redirect count is 0 for all of them -- kept for defense in depth,
consistent with every other district-join in this project going through
one shared resolution path.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, county_map, district_identity_reference, resolve_district_code,
    num, RAW,
)

# year -> (fiscal_year, header_row, county_idx, dist_idx, name_idx,
#          category_start, category_stop, total_idx, publication_version)
SPECS = {
    "2015-16": (2016, 7, 0, 2, 1, 4, 16, 16, "FY16 original"),
    "2016-17": (2017, 7, 0, 2, 1, 4, 18, 18, "FY17 original"),
    "2017-18": (2018, 5, 0, 1, 2, 7, 20, 20, "FY18 Approp Act"),
    "2018-19": (2019, 5, 0, 1, 2, 6, 13, 13, "FY19 Approp Act Revised"),
    "2019-20": (2020, 5, 0, 1, 2, 6, 14, 14, "FY20 Revised"),
    "2020-21": (2021, 5, 0, 1, 2, 6, 14, 14, "FY21 Revised"),
    "2021-22": (2022, 5, 0, 1, 2, 4, 13, 13, "FY22 Revised Aug 2021"),
    "2022-23": (2023, 5, 0, 1, 2, 4, 13, 13, "FY23 Revised"),
    "2023-24": (2024, 5, 0, 1, 2, 4, 13, 13, "FY24 GBM"),
}


def category_code(label: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", label.lower())).strip("_")


def load_year(conn, counties: dict[str, int], known_regular: set[str],
              charter_by_number: dict[str, str], year: str) -> tuple[int, int, int, int, int]:
    fiscal_year, h, ci, di, ni, start, stop, total_idx, pub_version = SPECS[year]
    path = next(p for p in (RAW / "state_aid" / year / "files").glob("*.xlsx")
                if "district" in p.name.lower())

    source_file_id = register_source_file(
        conn, path, source_label="state_aid",
        publication_label=pub_version, fiscal_year=fiscal_year,
        notes=f"Sheet 0, header row {h}; category columns [{start}:{stop}), total at {total_idx}; "
              f"column layout per scripts/audit_aid_categories.py, re-verified against the file.",
    )
    load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)

    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    # Composite header: 2015-16 and 2016-17 split each category name across
    # several merged header rows (e.g. row6 "EQUALIZATION", row7 "AID" in
    # the SAME column) -- reading row h alone there gives incomplete/
    # duplicate fragments like bare "AID" for several different columns,
    # which collapsed multiple real categories onto one category_id and
    # silently dropped most of their dollar amounts (caught by
    # validate_full_load.py's independent reconciliation: FY2017 had
    # mismatches on all 577 districts). Concatenating every header row from
    # 1 through h per column reconstructs the full name for every year;
    # for the single-clean-row years (h=5) rows 1-4 only ever touch column 0
    # (a title string), so this is a no-op there.
    header_rows = list(ws.iter_rows(min_row=1, max_row=h, values_only=True))
    category_labels = []
    for idx in range(start, stop):
        fragments = [str(r[idx]).replace("\n", " ").strip()
                     for r in header_rows if idx < len(r) and r[idx] and str(r[idx]).strip()]
        category_labels.append(" ".join(fragments))
    if len(set(category_labels)) != len(category_labels):
        raise ValueError(f"{year}: composite category labels are not unique: {category_labels}")

    category_ids = {}
    for label in category_labels:
        row = conn.execute(
            """
            INSERT INTO aid_category (category_code, category_label)
            VALUES (%s, %s)
            ON CONFLICT (category_code) DO UPDATE SET category_label = EXCLUDED.category_label
            RETURNING category_id
            """,
            (category_code(label), label),
        ).fetchone()
        category_ids[label] = row[0]

    conn.execute("DELETE FROM state_aid WHERE source_file_id = %s", (source_file_id,))

    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    redirected_count = 0
    for row in ws.iter_rows(min_row=h + 1, values_only=True):
        rows_read += 1
        county_name = row[ci] if ci < len(row) else None
        district_num = row[di] if di < len(row) else None
        county_code = counties.get(str(county_name or "").lower().replace(" ", ""))
        district_code, redirected = resolve_district_code(
            county_code, district_num, known_regular, charter_by_number)
        if district_code is None:
            rows_rejected += 1
            continue
        rows_selected += 1
        redirected_count += redirected
        district_name = row[ni] if ni < len(row) else None
        if not redirected:
            upsert_district(conn, district_code, district_name, f"{county_code:02d}",
                             county_name, source_file_id)

        for offset, label in enumerate(category_labels):
            idx = start + offset
            amount = num(row[idx]) if idx < len(row) else None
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
                (district_code, fiscal_year, pub_version, category_ids[label],
                 amount, amount == 0, source_file_id, load_run_id),
            )
            rows_loaded += 1

    wb.close()
    finish_load_run(conn, load_run_id, rows_read, rows_selected, rows_rejected, rows_loaded)
    return rows_read, rows_selected, rows_rejected, rows_loaded, redirected_count


def main() -> int:
    counties = county_map()
    known_regular, charter_by_number = district_identity_reference()
    conn = connect()
    try:
        totals = {"read": 0, "selected": 0, "rejected": 0, "loaded": 0, "redirected": 0}
        for year in sorted(SPECS):
            r, s, rj, l, redirected = load_year(conn, counties, known_regular, charter_by_number, year)
            conn.commit()
            fiscal_year = SPECS[year][0]
            print(f"state_aid FY{fiscal_year} ({year}): read={r} districts_selected={s} "
                  f"category_cells_rejected={rj} category_cells_loaded={l} "
                  f"charter_host_county_redirects={redirected}")
            totals["read"] += r; totals["selected"] += s; totals["rejected"] += rj
            totals["loaded"] += l; totals["redirected"] += redirected
        print(f"state_aid historical totals: {totals}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
