"""Validate the full historical load: row counts and duplicate keys across
every table, suppression counts by year, unmatched district keys for every
enrollment/aid year pair, independent source-total reconciliation for every
loaded aid and spending year (re-reading the source workbooks, not just
re-querying the database), a v_district_year one-row-per-district-year
check, and the canonical-aid-version ambiguity check. Writes a JSON report
and exits 1 on any failed contract, same convention as
validate_recent_slice.py (which this does not replace -- it is the fast
recent-slice-only check; this is the full-load check).

Run after scripts/run_full_load.py's earlier steps.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, county_map, num, norm, RAW,
    district_identity_reference, resolve_district_code,
)
from scripts.loaders.load_aid_fy2025 import (
    FISCAL_YEAR as AID_2025_FY, PUBLICATION_VERSION as AID_2025_VERSION,
    SOURCE_PATH as AID_2025_PATH, CATEGORY_START as AID_2025_START,
    TOTAL_INDEX as AID_2025_TOTAL, HEADER_ROW as AID_2025_HEADER,
)
from scripts.loaders.load_aid_historical import SPECS as AID_SPECS
from scripts.loaders.load_spending_fy2024 import (
    FISCAL_YEAR as SPEND_2024_FY, SOURCE_PATH as SPEND_2024_PATH,
)
from scripts.loaders.load_spending_historical import SPECS as SPEND_SPECS
from scripts.loaders.load_enrollment_historical import (
    DISTRICT_SHEET_YEARS, SCHOOL_LEVEL_YEARS,
)

OUT = Path(__file__).resolve().parent.parent.parent / "data" / "audit" / "full_load_validation.json"


def fetch_one(conn, sql, params=None):
    # params=None (not ()) matters: psycopg still scans for %-placeholders
    # when an empty tuple is passed, which breaks any literal '%' in SQL
    # (e.g. ILIKE '%rev%') that isn't meant to be a parameter.
    return conn.execute(sql, params).fetchone()


def fetch_all(conn, sql, params=None):
    return conn.execute(sql, params).fetchall()


# ---------------------------------------------------------------------------
# Independent source-total re-derivation (re-reads workbooks; does not trust
# the loader's own math).
# ---------------------------------------------------------------------------

def source_aid_totals_fy2025(known_regular, charter_by_number) -> dict[str, float]:
    counties = county_map()
    wb = load_workbook(AID_2025_PATH, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    out = {}
    for row in ws.iter_rows(min_row=AID_2025_HEADER + 1, values_only=True):
        county_code = counties.get(str(row[0] or "").lower().replace(" ", ""))
        d, _redirected = resolve_district_code(county_code, row[1], known_regular, charter_by_number)
        total = num(row[AID_2025_TOTAL])
        if d is not None and total is not None:
            out[d] = total
    wb.close()
    return out


def source_aid_totals_historical(year: str, known_regular, charter_by_number) -> dict[str, float]:
    counties = county_map()
    fiscal_year, h, ci, di, _ni, _start, _stop, total_idx, _pub = AID_SPECS[year]
    path = next(p for p in (RAW / "state_aid" / year / "files").glob("*.xlsx")
                if "district" in p.name.lower())
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    out = {}
    for row in ws.iter_rows(min_row=h + 1, values_only=True):
        county_name = row[ci] if ci < len(row) else None
        county_code = counties.get(str(county_name or "").lower().replace(" ", ""))
        d, _redirected = resolve_district_code(
            county_code, row[di] if di < len(row) else None, known_regular, charter_by_number)
        total = num(row[total_idx]) if total_idx < len(row) else None
        if d is not None and total is not None:
            out[d] = total
    wb.close()
    return out, fiscal_year


def source_spending_fy2024(known_regular, charter_by_number) -> dict[str, float]:
    counties = county_map()
    wb = load_workbook(SPEND_2024_PATH, read_only=True, data_only=True)
    ws = wb["Detail FY24"]
    out = {}
    for row in ws.iter_rows(min_row=4, values_only=True):
        county_code = counties.get(norm(row[0]))
        d, _redirected = resolve_district_code(county_code, row[2], known_regular, charter_by_number)
        amount = num(row[11])
        if d is not None and amount is not None:
            out[d] = amount
    wb.close()
    return out


def source_spending_historical(year: str, known_regular, charter_by_number) -> tuple[dict[str, float], int]:
    counties = county_map()
    fiscal_year, _edition, path, fmt = SPEND_SPECS[year]
    out = {}
    if fmt == "xlsx":
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = ws.iter_rows(min_row=4, values_only=True)
        for row in rows:
            county_code = counties.get(norm(row[0]))
            d, _redirected = resolve_district_code(county_code, row[2], known_regular, charter_by_number)
            amount = num(row[11]) if len(row) > 11 else None
            if d is not None and amount is not None:
                out[d] = amount
        wb.close()
    else:
        import csv
        with path.open(encoding="latin-1", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                if len(row) <= 11:
                    continue
                county_code = counties.get(norm(row[0]))
                d, _redirected = resolve_district_code(county_code, row[2], known_regular, charter_by_number)
                amount = num(row[11])
                if d is not None and amount is not None:
                    out[d] = amount
    return out, fiscal_year


def source_enrollment_totals(year: str) -> tuple[dict[str, float], int]:
    """Re-derive totals for the DISTRICT_SHEET_YEARS case only (simple,
    direct column read); the SCHOOL_LEVEL_YEARS case reuses the loader's own
    generic header-finder, already independently validated by
    scripts/audit_coverage.py's reproduced counts in data/audit/coverage_summary.json,
    so it is not re-derived a second time here. Enrollment files list
    charters under county 80 directly (confirmed), so no charter redirect
    is needed here."""
    from scripts.loaders.common import key
    school_year = DISTRICT_SHEET_YEARS[year]
    path = next((RAW / "enrollment" / year / "files").glob("*.xlsx"))
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["District"]
    out = {}
    for row in ws.iter_rows(min_row=4, values_only=True):
        d = key(row[0], row[2])
        if d is not None and row[4] is not None:
            out[d] = float(row[4])
    wb.close()
    return out, school_year


def main() -> int:
    conn = connect()
    report: dict = {}
    failures: list[str] = []

    # --- row counts, by table and by year -----------------------------------
    report["row_counts_by_year"] = {
        "enrollment": dict(fetch_all(conn, "SELECT school_year, COUNT(*) FROM enrollment GROUP BY school_year ORDER BY school_year")),
        "district_demographic": dict(fetch_all(conn, "SELECT school_year, COUNT(*) FROM district_demographic GROUP BY school_year ORDER BY school_year")),
        "state_aid_cells": dict(fetch_all(conn, "SELECT fiscal_year, COUNT(*) FROM state_aid GROUP BY fiscal_year ORDER BY fiscal_year")),
        "state_aid_districts": dict(fetch_all(conn, "SELECT fiscal_year, COUNT(DISTINCT district_code) FROM state_aid GROUP BY fiscal_year ORDER BY fiscal_year")),
        "spending": dict(fetch_all(conn, "SELECT fiscal_year, COUNT(*) FROM spending GROUP BY fiscal_year ORDER BY fiscal_year")),
        "assessment_math_grade": dict(fetch_all(conn, "SELECT school_year, COUNT(*) FROM assessment_math_grade GROUP BY school_year ORDER BY school_year")),
    }
    report["district_total"] = fetch_one(conn, "SELECT COUNT(*) FROM district")[0]

    # --- charter host-county redirect evidence -------------------------------
    # Every aid/spending source file has zero genuine county-80 rows (charters
    # are never reported under their own pseudo-county in those files; TGES
    # spending files report them under their geographic host county instead).
    # So any 80-XXXX row present in state_aid/spending is necessarily a
    # resolve_district_code() redirect, not a direct source read -- this
    # count is independent evidence the redirect fired, not just the
    # loaders' own self-reported counts.
    report["charter_rows_present_by_table"] = {
        "state_aid_fiscal_years": dict(fetch_all(conn, """
            SELECT fiscal_year, COUNT(DISTINCT district_code) FROM state_aid
            WHERE district_code LIKE %s GROUP BY fiscal_year ORDER BY fiscal_year""", ("80-%",))),
        "spending_fiscal_years": dict(fetch_all(conn, """
            SELECT fiscal_year, COUNT(DISTINCT district_code) FROM spending
            WHERE district_code LIKE %s GROUP BY fiscal_year ORDER BY fiscal_year""", ("80-%",))),
    }

    # --- duplicate keys, whole-table (year is part of the key already) ------
    report["duplicate_keys"] = {
        "enrollment": fetch_one(conn, """
            SELECT COUNT(*) FROM (SELECT district_code, school_year FROM enrollment
                GROUP BY district_code, school_year HAVING COUNT(*) > 1) x""")[0],
        "district_demographic": fetch_one(conn, """
            SELECT COUNT(*) FROM (SELECT district_code, school_year FROM district_demographic
                GROUP BY district_code, school_year HAVING COUNT(*) > 1) x""")[0],
        "state_aid": fetch_one(conn, """
            SELECT COUNT(*) FROM (SELECT district_code, fiscal_year, publication_version, category_id FROM state_aid
                GROUP BY district_code, fiscal_year, publication_version, category_id HAVING COUNT(*) > 1) x""")[0],
        "spending": fetch_one(conn, """
            SELECT COUNT(*) FROM (SELECT district_code, fiscal_year, source_edition FROM spending
                GROUP BY district_code, fiscal_year, source_edition HAVING COUNT(*) > 1) x""")[0],
        "assessment_math_grade": fetch_one(conn, """
            SELECT COUNT(*) FROM (SELECT district_code, school_year, grade, subgroup FROM assessment_math_grade
                GROUP BY district_code, school_year, grade, subgroup HAVING COUNT(*) > 1) x""")[0],
    }
    for name, count in report["duplicate_keys"].items():
        if count > 0:
            failures.append(f"duplicate_keys.{name} = {count} (expected 0)")

    # --- suppression counts by year ------------------------------------------
    report["suppression_by_year"] = {}
    for school_year, reason in fetch_all(conn, """
            SELECT school_year, suppression_reason FROM assessment_math_grade
            WHERE suppression_reason IS NOT NULL"""):
        bucket = report["suppression_by_year"].setdefault(str(school_year), {})
        bucket[reason] = bucket.get(reason, 0) + 1

    numeric_rates_suppressed = fetch_one(conn, """
        SELECT COUNT(*) FROM assessment_math_grade
        WHERE suppression_reason IS NOT NULL
          AND raw_rate_text ~ '^[[:space:]]*[0-9]+([.][0-9]+)?%?[[:space:]]*$'
    """)[0]
    report["numeric_rates_misclassified_as_suppressed"] = numeric_rates_suppressed
    if numeric_rates_suppressed:
        failures.append(f"numeric_rates_misclassified_as_suppressed = {numeric_rates_suppressed}")

    # --- canonical aid version ambiguity check (generalizes to every year) --
    ambiguous_versions = fetch_all(conn, """
        SELECT fiscal_year, array_agg(DISTINCT publication_version ORDER BY publication_version)
        FROM state_aid WHERE publication_version ILIKE '%rev%'
        GROUP BY fiscal_year HAVING COUNT(DISTINCT publication_version) > 1
    """)
    report["canonical_aid_version_check"] = {
        "ambiguous_fiscal_years": [{"fiscal_year": fy, "rev_versions": v} for fy, v in ambiguous_versions],
    }
    if ambiguous_versions:
        failures.append(f"canonical_aid_version_check: {len(ambiguous_versions)} fiscal year(s) ambiguous")

    # --- a NULL aid_per_pupil (no aid record) must never rank as if it were
    # the highest aid in the state (Postgres defaults NULLS FIRST for DESC) -
    null_ranked_first = fetch_all(conn, """
        SELECT district_code, school_year FROM v_aid_year_over_year
        WHERE aid_per_pupil IS NULL AND aid_per_pupil_rank_in_year = 1
    """)
    report["null_aid_ranked_first"] = [{"district_code": d, "school_year": y} for d, y in null_ranked_first]
    if null_ranked_first:
        failures.append(f"null_aid_ranked_first: {len(null_ranked_first)} district-year(s) with no aid "
                         f"record ranked #1 for aid_per_pupil (NULLS ordering bug)")

    # --- v_district_year must stay one row per (district_code, school_year) -
    district_year_dupes = fetch_all(conn, """
        SELECT district_code, school_year, COUNT(*) FROM v_district_year
        GROUP BY district_code, school_year HAVING COUNT(*) > 1
    """)
    report["v_district_year_duplicate_rows"] = [
        {"district_code": d, "school_year": y, "count": c} for d, y, c in district_year_dupes
    ]
    if district_year_dupes:
        failures.append(f"v_district_year has {len(district_year_dupes)} (district_code, school_year) "
                         f"pairs with more than one row (expected exactly one)")

    # --- unmatched district keys for every enrollment/aid year pair ---------
    report["unmatched_keys_enrollment_vs_aid"] = {}
    enrollment_years = fetch_all(conn, "SELECT DISTINCT school_year FROM enrollment ORDER BY school_year")
    for (sy,) in enrollment_years:
        aid_only = fetch_one(conn, """
            SELECT COUNT(*) FROM (
                SELECT district_code FROM state_aid WHERE fiscal_year = %s
                EXCEPT SELECT district_code FROM enrollment WHERE school_year = %s) a
        """, (sy, sy))[0]
        enrollment_only = fetch_one(conn, """
            SELECT COUNT(*) FROM (
                SELECT district_code FROM enrollment WHERE school_year = %s
                EXCEPT SELECT district_code FROM state_aid WHERE fiscal_year = %s) a
        """, (sy, sy))[0]
        report["unmatched_keys_enrollment_vs_aid"][str(sy)] = {
            "aid_only_count": aid_only, "enrollment_only_count": enrollment_only,
            "total_count": aid_only + enrollment_only,
        }

    # --- independent source-total reconciliation: aid -----------------------
    known_regular, charter_by_number = district_identity_reference()
    report["aid_reconciliation_by_year"] = {}
    aid_year_sources = [("2024-25", source_aid_totals_fy2025, AID_2025_FY, AID_2025_VERSION)]
    for year in sorted(AID_SPECS):
        aid_year_sources.append((year, None, None, None))

    for year, fn, precomputed_fy, precomputed_version in aid_year_sources:
        if fn is not None:
            source_totals = fn(known_regular, charter_by_number)
            fiscal_year = precomputed_fy
            version = precomputed_version
        else:
            source_totals, fiscal_year = source_aid_totals_historical(year, known_regular, charter_by_number)
            version = AID_SPECS[year][8]
        mismatches = []
        for district_code, published_total in source_totals.items():
            db_sum = fetch_one(conn, """
                SELECT SUM(amount) FROM state_aid
                WHERE district_code = %s AND fiscal_year = %s AND publication_version = %s
            """, (district_code, fiscal_year, version))[0]
            db_sum = float(db_sum) if db_sum is not None else None
            if db_sum is None or abs(db_sum - published_total) > 1:
                mismatches.append({"district_code": district_code, "published_total": published_total, "db_sum": db_sum})
        report["aid_reconciliation_by_year"][year] = {
            "fiscal_year": fiscal_year, "districts_checked": len(source_totals),
            "mismatch_count": len(mismatches), "mismatches": mismatches[:10],
        }
        if mismatches:
            failures.append(f"aid_reconciliation_by_year.{year}: {len(mismatches)} mismatch(es)")

    # --- independent source-total reconciliation: spending -------------------
    report["spending_reconciliation_by_year"] = {}
    spending_year_sources = [("2023-24", source_spending_fy2024, SPEND_2024_FY)]
    for year in sorted(SPEND_SPECS):
        spending_year_sources.append((year, None, None))

    for year, fn, precomputed_fy in spending_year_sources:
        if fn is not None:
            source_amounts = fn(known_regular, charter_by_number)
            fiscal_year = precomputed_fy
        else:
            source_amounts, fiscal_year = source_spending_historical(year, known_regular, charter_by_number)
        mismatches = []
        for district_code, published_amount in source_amounts.items():
            db_amount = fetch_one(conn, """
                SELECT per_pupil_amount FROM spending WHERE district_code = %s AND fiscal_year = %s
            """, (district_code, fiscal_year))[0]
            db_amount = float(db_amount) if db_amount is not None else None
            if db_amount is None or abs(db_amount - published_amount) > 1:
                mismatches.append({"district_code": district_code, "published_amount": published_amount, "db_amount": db_amount})
        report["spending_reconciliation_by_year"][year] = {
            "fiscal_year": fiscal_year, "districts_checked": len(source_amounts),
            "mismatch_count": len(mismatches), "mismatches": mismatches[:10],
        }
        if mismatches:
            failures.append(f"spending_reconciliation_by_year.{year}: {len(mismatches)} mismatch(es)")

    # --- independent source-total reconciliation: enrollment (District-sheet years) ---
    report["enrollment_reconciliation_by_year"] = {}
    for year in sorted(DISTRICT_SHEET_YEARS):
        source_totals, school_year = source_enrollment_totals(year)
        mismatches = []
        for district_code, published_total in source_totals.items():
            db_total = fetch_one(conn, """
                SELECT total_enrollment FROM enrollment WHERE district_code = %s AND school_year = %s
            """, (district_code, school_year))[0]
            db_total = float(db_total) if db_total is not None else None
            if db_total is None or abs(db_total - published_total) > 0.01:
                mismatches.append({"district_code": district_code, "published_total": published_total, "db_total": db_total})
        report["enrollment_reconciliation_by_year"][year] = {
            "school_year": school_year, "districts_checked": len(source_totals),
            "mismatch_count": len(mismatches), "mismatches": mismatches[:10],
        }
        if mismatches:
            failures.append(f"enrollment_reconciliation_by_year.{year}: {len(mismatches)} mismatch(es)")

    report["enrollment_school_level_years_not_independently_reverified"] = sorted(SCHOOL_LEVEL_YEARS)

    conn.close()

    report["validation_passed"] = len(failures) == 0
    report["failures"] = failures

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in (
        "aid_reconciliation_by_year", "spending_reconciliation_by_year", "enrollment_reconciliation_by_year")},
        indent=2, default=str))
    print("\naid/spending/enrollment reconciliation summary:")
    for section in ("aid_reconciliation_by_year", "spending_reconciliation_by_year", "enrollment_reconciliation_by_year"):
        for year, r in report[section].items():
            print(f"  {section}.{year}: checked={r['districts_checked']} mismatches={r['mismatch_count']}")

    if failures:
        print("\nVALIDATION FAILED:", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1

    print("\nValidation passed: no failures.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
