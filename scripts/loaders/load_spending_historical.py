"""Load audited per-pupil spending for FY2016 through FY2023. FY2024 is
loaded separately by load_spending_fy2024.py.

Every one of these files (xlsx and csv alike) was opened and checked
directly; all seven share the same positional column layout: county name,
district name, district number, ... Calculated Per Pupil Amount as the
12th column (index 11) -- the csv files use different header text
(CONAME/DISTNAME/DIST/.../PP20 or PP21) but the same positions. The xlsx
files all have their header on row 3 and data starting row 4, matching
load_spending_fy2024.py exactly; the csv files have no title rows, so the
header is row 1 (index 0) and data starts row 2 (index 1).

  year      fiscal_year  format  path (under data/raw/tges/)
  2015-16   FY2016       xlsx    2018/files/DETAIL_FY16_JUNE.XLSX
  2016-17   FY2017       xlsx    2018/files/DETAIL_FY17_JUNE.XLSX
  2017-18   FY2018       xlsx    2020/files/DETAIL_FY18_OCT_accessible_et.xlsx
  2018-19   FY2019       xlsx    2020/files/DETAIL_FY19_OCT_accessible_et.xlsx
  2019-20   FY2020       csv     2022/files/DETAIL_FY20.CSV
  2020-21   FY2021       csv     2022/files/DETAIL_FY21.CSV
  2021-22   FY2022       xlsx    2024/tges_2021-22_audited_detail.xlsx
  2022-23   FY2023       xlsx    2025/tges_2022-23_audited_detail.xlsx

Same two-pass pattern as load_spending_fy2024.py: pass 1 reads a file and
only detects duplicate-district conflicts (no DB writes); pass 2 writes,
only if pass 1 found nothing wrong for that file. A failed load_run record
is still written for a conflicting year, but zero spending rows from it.

Every one of these eight files lists charter schools under their
geographic HOST county, not the charter pseudo-county 80 (confirmed by
direct inspection, same pattern as FY2024 -- see
scripts/loaders/common.py's resolve_district_code() docstring). Each row's
key is resolved through that shared function rather than raw key(), and a
row redirected to a charter's real code skips upsert_district (its host
county/name here would be wrong for that charter's identity -- it must
already be registered from enrollment/aid/SPR).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, county_map, district_identity_reference, resolve_district_code,
    num, norm, RAW,
)

DENOMINATOR_DEFINITION = "Daily Enrollment Plus Sent Pupils"

# year -> (fiscal_year, source_edition, relative_path, format)
SPECS = {
    "2015-16": (2016, "audited FY16", RAW / "tges" / "2018" / "files" / "DETAIL_FY16_JUNE.XLSX", "xlsx"),
    "2016-17": (2017, "audited FY17", RAW / "tges" / "2018" / "files" / "DETAIL_FY17_JUNE.XLSX", "xlsx"),
    "2017-18": (2018, "audited FY18", RAW / "tges" / "2020" / "files" / "DETAIL_FY18_OCT_accessible_et.xlsx", "xlsx"),
    "2018-19": (2019, "audited FY19", RAW / "tges" / "2020" / "files" / "DETAIL_FY19_OCT_accessible_et.xlsx", "xlsx"),
    "2019-20": (2020, "audited FY20", RAW / "tges" / "2022" / "files" / "DETAIL_FY20.CSV", "csv"),
    "2020-21": (2021, "audited FY21", RAW / "tges" / "2022" / "files" / "DETAIL_FY21.CSV", "csv"),
    "2021-22": (2022, "audited FY22", RAW / "tges" / "2024" / "tges_2021-22_audited_detail.xlsx", "xlsx"),
    "2022-23": (2023, "audited FY23", RAW / "tges" / "2025" / "tges_2022-23_audited_detail.xlsx", "xlsx"),
}


def read_rows_xlsx(path: Path, counties, known_regular, charter_by_number) -> list[tuple]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(min_row=4, values_only=True))
    wb.close()
    parsed = []
    for row in rows:
        county_name, district_name, district_num = row[0], row[1], row[2]
        county_code = counties.get(norm(county_name))
        district_code, redirected = resolve_district_code(
            county_code, district_num, known_regular, charter_by_number)
        per_pupil_amount = num(row[11]) if len(row) > 11 else None
        parsed.append((district_code, district_name, county_code, county_name, per_pupil_amount, redirected))
    return parsed


def read_rows_csv(path: Path, counties, known_regular, charter_by_number) -> list[tuple]:
    parsed = []
    with path.open(encoding="latin-1", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # header
        for row in reader:
            if len(row) <= 11:
                continue
            county_name, district_name, district_num = row[0], row[1], row[2]
            county_code = counties.get(norm(county_name))
            district_code, redirected = resolve_district_code(
                county_code, district_num, known_regular, charter_by_number)
            per_pupil_amount = num(row[11])
            parsed.append((district_code, district_name, county_code, county_name, per_pupil_amount, redirected))
    return parsed


def find_conflicts(parsed: list[tuple]) -> list[dict]:
    seen_amounts: dict[str, float] = {}
    conflicts = []
    for district_code, _name, _cc, _cn, per_pupil_amount, _redirected in parsed:
        if district_code is None or per_pupil_amount is None:
            continue
        if district_code in seen_amounts:
            prior = seen_amounts[district_code]
            if abs(prior - per_pupil_amount) > 0.01:
                conflicts.append({
                    "district_code": district_code,
                    "first_seen_amount": prior,
                    "duplicate_amount": per_pupil_amount,
                })
        else:
            seen_amounts[district_code] = per_pupil_amount
    return conflicts


def load_year(conn, counties, known_regular, charter_by_number, year: str) -> tuple[int, int, int, int, int, bool]:
    fiscal_year, source_edition, path, fmt = SPECS[year]
    reader = read_rows_xlsx if fmt == "xlsx" else read_rows_csv
    parsed = reader(path, counties, known_regular, charter_by_number)
    conflicts = find_conflicts(parsed)
    redirected_count = sum(1 for p in parsed if p[5])

    source_file_id = register_source_file(
        conn, path, source_label="tges",
        publication_label=source_edition, fiscal_year=fiscal_year,
        notes=f"{fmt} detail file; Calculated Per Pupil Amount / PP column at index 11.",
    )
    load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)
    conn.commit()  # metadata/ledger rows durable regardless of outcome

    if conflicts:
        finish_load_run(conn, load_run_id, len(parsed), 0, len(parsed), 0, status="failed")
        conn.commit()
        print(f"spending FY{fiscal_year} ({year}): {len(conflicts)} duplicate row(s) disagree "
              f"with their first-seen value; no rows written.", file=sys.stderr)
        for c in conflicts:
            print(f"  {c}", file=sys.stderr)
        return len(parsed), 0, len(parsed), 0, redirected_count, True

    conn.execute("DELETE FROM spending WHERE source_file_id = %s", (source_file_id,))

    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    seen: set[str] = set()
    for district_code, district_name, county_code, county_name, per_pupil_amount, redirected in parsed:
        rows_read += 1
        if district_code is None or per_pupil_amount is None:
            rows_rejected += 1
            continue
        if district_code in seen:
            rows_rejected += 1
            continue
        seen.add(district_code)

        rows_selected += 1
        if not redirected:
            upsert_district(conn, district_code, district_name, f"{county_code:02d}",
                             county_name, source_file_id)
        conn.execute(
            """
            INSERT INTO spending
                (district_code, fiscal_year, source_edition, per_pupil_amount,
                 denominator_definition, source_file_id, load_run_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (district_code, fiscal_year, source_edition) DO UPDATE SET
                per_pupil_amount = EXCLUDED.per_pupil_amount,
                denominator_definition = EXCLUDED.denominator_definition,
                source_file_id = EXCLUDED.source_file_id,
                load_run_id = EXCLUDED.load_run_id
            """,
            (district_code, fiscal_year, source_edition, per_pupil_amount,
             DENOMINATOR_DEFINITION, source_file_id, load_run_id),
        )
        rows_loaded += 1

    finish_load_run(conn, load_run_id, rows_read, rows_selected, rows_rejected, rows_loaded)
    return rows_read, rows_selected, rows_rejected, rows_loaded, redirected_count, False


def main() -> int:
    counties = county_map()
    known_regular, charter_by_number = district_identity_reference()
    conn = connect()
    try:
        totals = {"read": 0, "selected": 0, "rejected": 0, "loaded": 0, "redirected": 0}
        any_failed = False
        for year in sorted(SPECS):
            r, s, rj, l, redirected, failed = load_year(conn, counties, known_regular, charter_by_number, year)
            conn.commit()
            fiscal_year = SPECS[year][0]
            status = "FAILED (conflict)" if failed else "ok"
            print(f"spending FY{fiscal_year} ({year}) [{status}]: read={r} selected={s} "
                  f"rejected={rj} loaded={l} charter_host_county_redirects={redirected}")
            totals["read"] += r; totals["selected"] += s; totals["rejected"] += rj
            totals["loaded"] += l; totals["redirected"] += redirected
            any_failed = any_failed or failed
        print(f"spending historical totals: {totals}")
        return 1 if any_failed else 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
