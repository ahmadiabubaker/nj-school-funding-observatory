"""Validate the first recent-year slice: row counts, duplicate keys,
null/suppression counts, aid-category sums against published totals, and
hand-traced districts independently re-read from the source workbooks (not
just re-queried from the database). Writes a JSON report and prints a
summary.

Exits 1 (and prints "VALIDATION FAILED: ...") if any contract is violated:
a duplicate key, an aid-category mismatch, or a hand-trace mismatch against
source. A nonzero exit is meant to stop a build, not just annotate one.

Run after db/apply_migrations.py and the four load_* scripts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import connect, county_map, key, num, RAW

OUT = Path(__file__).resolve().parent.parent.parent / "data" / "audit" / "recent_slice_validation.json"

HAND_TRACE_DISTRICTS = ["01-0010", "01-0110", "03-0040"]  # Absecon, Atlantic City, Allendale (Bergen)

ENROLLMENT_PATH = RAW / "enrollment" / "2024-25" / "files" / "enrollment_2425.xlsx"
AID_PATH = RAW / "state_aid" / "2024-25" / "files" / "FY25 GBM District Details Rev.xlsx"
SPENDING_PATH = RAW / "tges" / "2025" / "tges_2023-24_audited_detail.xlsx"


def fetch_one(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()


def source_enrollment_by_district() -> dict[str, float]:
    wb = load_workbook(ENROLLMENT_PATH, read_only=True, data_only=True)
    ws = wb["District"]
    out = {}
    for row in ws.iter_rows(min_row=4, values_only=True):
        d = key(row[0], row[2])
        if d is not None and row[4] is not None:
            out[d] = float(row[4])
    wb.close()
    return out


def source_aid_total_by_district() -> dict[str, float]:
    counties = county_map()
    wb = load_workbook(AID_PATH, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    out = {}
    for row in ws.iter_rows(min_row=6, values_only=True):
        county_code = counties.get(str(row[0] or "").lower().replace(" ", ""))
        d = key(county_code, row[1])
        total = num(row[13])
        if d is not None and total is not None:
            out[d] = total
    wb.close()
    return out


def source_spending_by_district() -> dict[str, float]:
    counties = county_map()
    wb = load_workbook(SPENDING_PATH, read_only=True, data_only=True)
    ws = wb["Detail FY24"]
    out = {}
    for row in ws.iter_rows(min_row=4, values_only=True):
        county_code = counties.get(str(row[0] or "").lower().replace(" ", ""))
        d = key(county_code, row[2])
        amount = num(row[11])
        if d is not None and amount is not None:
            out[d] = amount
    wb.close()
    return out


def main() -> int:
    conn = connect()
    report: dict = {}
    failures: list[str] = []

    report["row_counts"] = {
        "district": fetch_one(conn, "SELECT COUNT(*) FROM district")[0],
        "enrollment_2025": fetch_one(conn, "SELECT COUNT(*) FROM enrollment WHERE school_year=2025")[0],
        "district_demographic_2025": fetch_one(
            conn, "SELECT COUNT(*) FROM district_demographic WHERE school_year=2025")[0],
        "state_aid_fy2025_cells": fetch_one(
            conn, "SELECT COUNT(*) FROM state_aid WHERE fiscal_year=2025")[0],
        "state_aid_fy2025_districts": fetch_one(
            conn, "SELECT COUNT(DISTINCT district_code) FROM state_aid WHERE fiscal_year=2025")[0],
        "spending_fy2024": fetch_one(conn, "SELECT COUNT(*) FROM spending WHERE fiscal_year=2024")[0],
        "assessment_math_grade_2025": fetch_one(
            conn, "SELECT COUNT(*) FROM assessment_math_grade WHERE school_year=2025")[0],
    }

    report["duplicate_keys"] = {
        "enrollment": fetch_one(conn, """
            SELECT COUNT(*) FROM (
                SELECT district_code, school_year FROM enrollment
                GROUP BY district_code, school_year HAVING COUNT(*) > 1
            ) x
        """)[0],
        "state_aid": fetch_one(conn, """
            SELECT COUNT(*) FROM (
                SELECT district_code, fiscal_year, publication_version, category_id FROM state_aid
                GROUP BY district_code, fiscal_year, publication_version, category_id HAVING COUNT(*) > 1
            ) x
        """)[0],
        "assessment_math_grade": fetch_one(conn, """
            SELECT COUNT(*) FROM (
                SELECT district_code, school_year, grade, subgroup FROM assessment_math_grade
                GROUP BY district_code, school_year, grade, subgroup HAVING COUNT(*) > 1
            ) x
        """)[0],
    }
    for name, count in report["duplicate_keys"].items():
        if count > 0:
            failures.append(f"duplicate_keys.{name} = {count} (expected 0)")

    report["null_and_suppression"] = {
        "assessment_math_grade_2025_null_parsed_rate": fetch_one(conn, """
            SELECT COUNT(*) FROM assessment_math_grade
            WHERE school_year = 2025 AND parsed_rate IS NULL
        """)[0],
        "assessment_math_grade_2025_suppression_reasons": dict(conn.execute("""
            SELECT suppression_reason, COUNT(*) FROM assessment_math_grade
            WHERE school_year = 2025 AND suppression_reason IS NOT NULL
            GROUP BY suppression_reason ORDER BY COUNT(*) DESC
        """).fetchall()),
    }
    numeric_rates_suppressed = fetch_one(conn, """
        SELECT COUNT(*) FROM assessment_math_grade
        WHERE school_year = 2025 AND suppression_reason IS NOT NULL
          AND raw_rate_text ~ '^[[:space:]]*[0-9]+([.][0-9]+)?%?[[:space:]]*$'
    """)[0]
    report["numeric_rates_misclassified_as_suppressed"] = numeric_rates_suppressed
    if numeric_rates_suppressed:
        failures.append(f"numeric_rates_misclassified_as_suppressed = {numeric_rates_suppressed}")

    # Ambiguous canonical-aid-version check: fail if any fiscal year has more
    # than one distinct publication_version whose label contains "rev".
    # v_aid_canonical_version picks one deterministically either way, but a
    # second "rev" version means the "revision supersedes the original" rule
    # no longer identifies a single correct answer -- that must stop the
    # build, not be resolved silently by whichever one sorts first.
    ambiguous_versions = conn.execute("""
        SELECT fiscal_year, array_agg(DISTINCT publication_version ORDER BY publication_version)
        FROM state_aid
        WHERE publication_version ILIKE '%rev%'
        GROUP BY fiscal_year
        HAVING COUNT(DISTINCT publication_version) > 1
    """).fetchall()
    report["canonical_aid_version_check"] = {
        "ambiguous_fiscal_years": [{"fiscal_year": fy, "rev_versions": versions}
                                    for fy, versions in ambiguous_versions],
    }
    if ambiguous_versions:
        failures.append(
            f"canonical_aid_version_check: {len(ambiguous_versions)} fiscal year(s) have "
            f"more than one 'rev' publication_version -- v_aid_canonical_version cannot "
            f"disambiguate automatically"
        )

    # Aid category sum vs. published FY25 total column, re-derived from the
    # source workbook directly (independent of the loader's own math).
    source_aid = source_aid_total_by_district()
    mismatches = []
    for district_code, published_total in source_aid.items():
        # Sum only the canonical publication_version for the year, so this
        # check stays correct once a fiscal year ever carries more than one.
        db_sum = fetch_one(conn, """
            SELECT SUM(sa.amount) FROM state_aid sa
            JOIN v_aid_canonical_version v
                ON v.fiscal_year = sa.fiscal_year AND v.publication_version = sa.publication_version
            WHERE sa.district_code = %s AND sa.fiscal_year = 2025
        """, (district_code,))[0]
        db_sum = float(db_sum) if db_sum is not None else None
        if db_sum is None or abs(db_sum - published_total) > 1:
            mismatches.append({
                "district_code": district_code,
                "published_total": published_total,
                "db_sum": db_sum,
            })
    report["aid_category_sum_check"] = {
        "districts_checked": len(source_aid),
        "mismatches": mismatches,
        "mismatch_count": len(mismatches),
    }
    if mismatches:
        failures.append(f"aid_category_sum_check.mismatch_count = {len(mismatches)} (expected 0)")

    # Hand-traced districts: compare the database value to an independently
    # re-read source-workbook value, not just a second database query.
    source_enrollment = source_enrollment_by_district()
    source_spending = source_spending_by_district()

    report["hand_traced_districts"] = {}
    for d in HAND_TRACE_DISTRICTS:
        name_row = fetch_one(conn, "SELECT name, county_name, district_type FROM district WHERE district_code=%s", (d,))

        db_enrollment = fetch_one(conn, "SELECT total_enrollment FROM enrollment WHERE district_code=%s AND school_year=2025", (d,))
        db_enrollment_val = float(db_enrollment[0]) if db_enrollment and db_enrollment[0] is not None else None
        src_enrollment_val = source_enrollment.get(d)
        enrollment_match = (
            db_enrollment_val is not None and src_enrollment_val is not None
            and abs(db_enrollment_val - src_enrollment_val) < 0.01
        )

        db_aid = fetch_one(conn, """
            SELECT SUM(sa.amount) FROM state_aid sa
            JOIN v_aid_canonical_version v
                ON v.fiscal_year = sa.fiscal_year AND v.publication_version = sa.publication_version
            WHERE sa.district_code = %s AND sa.fiscal_year = 2025
        """, (d,))
        db_aid_val = float(db_aid[0]) if db_aid and db_aid[0] is not None else None
        src_aid_val = source_aid.get(d)
        aid_match = (
            db_aid_val is not None and src_aid_val is not None
            and abs(db_aid_val - src_aid_val) < 1
        )

        db_spending = fetch_one(conn, "SELECT per_pupil_amount FROM spending WHERE district_code=%s AND fiscal_year=2024", (d,))
        db_spending_val = float(db_spending[0]) if db_spending and db_spending[0] is not None else None
        src_spending_val = source_spending.get(d)
        spending_match = (
            db_spending_val is not None and src_spending_val is not None
            and abs(db_spending_val - src_spending_val) < 1
        )

        report["hand_traced_districts"][d] = {
            "district": name_row,
            "enrollment_2025": {"db": db_enrollment_val, "source": src_enrollment_val, "match": enrollment_match},
            "total_aid_fy2025": {"db": db_aid_val, "source": src_aid_val, "match": aid_match},
            "spending_fy2024": {"db": db_spending_val, "source": src_spending_val, "match": spending_match},
        }
        for field_name, matched in (("enrollment_2025", enrollment_match),
                                     ("total_aid_fy2025", aid_match),
                                     ("spending_fy2024", spending_match)):
            if not matched:
                failures.append(f"hand_traced_districts.{d}.{field_name} did not match source")

    # Full outer gap between aid and enrollment keys, both directions (must
    # match db/queries/04_aid_enrollment_full_outer.sql's row count).
    aid_only = fetch_one(conn, """
        SELECT COUNT(*) FROM (
            SELECT district_code, fiscal_year FROM state_aid WHERE fiscal_year = 2025
            EXCEPT
            SELECT district_code, school_year FROM enrollment WHERE school_year = 2025
        ) a
    """)[0]
    enrollment_only = fetch_one(conn, """
        SELECT COUNT(*) FROM (
            SELECT district_code, school_year FROM enrollment WHERE school_year = 2025
            EXCEPT
            SELECT district_code, fiscal_year FROM state_aid WHERE fiscal_year = 2025
        ) a
    """)[0]
    report["aid_enrollment_full_outer_gap"] = {
        "aid_only_count": aid_only,
        "enrollment_only_count": enrollment_only,
        "total_count": aid_only + enrollment_only,
    }

    conn.close()

    report["validation_passed"] = len(failures) == 0
    report["failures"] = failures

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))

    if failures:
        print("\nVALIDATION FAILED:", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1

    print("\nValidation passed: no failures.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
