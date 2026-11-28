"""Load FY2024 audited per-pupil spending (fiscal_year=2024).

Rule (docs/data_evaluation.md #4): use the published Calculated Per Pupil
Amount, whose denominator is Daily Enrollment Plus Sent Pupils -- not the
Fall Enrollment count used elsewhere. Keep that denominator definition on
the row so callers never mix it with enrollment-denominator figures.

This file, like every other TGES audited spending detail workbook checked
(FY2016 through FY2024), lists charter schools under their geographic HOST
county rather than the charter pseudo-county 80 used by enrollment/aid/SPR.
scripts/loaders/common.py's resolve_district_code() redirects those rows to
the charter's real "80-XXXX" code instead of silently creating a bogus
regular-county entry that would never join to that charter's own
enrollment/aid/outcome rows. When a row is redirected, its county
code/name here are the WRONG (host) county for upsert purposes, so
upsert_district is skipped for redirected rows -- the charter must already
be registered correctly from enrollment/aid/SPR.

Two passes, deliberately: pass 1 reads the whole sheet and only detects
conflicting duplicates, touching no fact table. Pass 2 writes, and only runs
if pass 1 found nothing wrong. This keeps a conflict from ever leaving
partial spending rows committed -- registering the source file and starting
a load_run record are still committed either way, since those are durable
metadata/ledger entries, not fact rows.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, county_map, district_identity_reference, resolve_district_code,
    num, norm, RAW,
)

FISCAL_YEAR = 2024
SOURCE_EDITION = "audited FY24"
SOURCE_PATH = RAW / "tges" / "2025" / "tges_2023-24_audited_detail.xlsx"
DENOMINATOR_DEFINITION = "Daily Enrollment Plus Sent Pupils"


def read_rows(counties: dict[str, int], known_regular: set[str], charter_by_number: dict[str, str]) -> list[tuple]:
    """Read and lightly validate every row once; no DB access here."""
    wb = load_workbook(SOURCE_PATH, read_only=True, data_only=True)
    ws = wb["Detail FY24"]
    rows = list(ws.iter_rows(min_row=4, values_only=True))
    wb.close()
    parsed = []
    for row in rows:
        county_name, district_name, district_num = row[0], row[1], row[2]
        county_code = counties.get(norm(county_name))
        district_code, redirected = resolve_district_code(
            county_code, district_num, known_regular, charter_by_number)
        per_pupil_amount = num(row[11])
        parsed.append((district_code, district_name, county_code, county_name, per_pupil_amount, redirected))
    return parsed


def find_conflicts(parsed: list[tuple]) -> list[dict]:
    """Two FY2018 rows and one FY2024 row are exact source duplicates
    (docs/data_evaluation.md #4): deduplicate on district+year, but a
    disagreement between duplicate values means that assumption no longer
    holds for this file and must stop the load, not be silently dropped."""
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


def main() -> int:
    counties = county_map()
    known_regular, charter_by_number = district_identity_reference()
    parsed = read_rows(counties, known_regular, charter_by_number)
    conflicts = find_conflicts(parsed)
    redirected_count = sum(1 for p in parsed if p[5])

    conn = connect()
    try:
        source_file_id = register_source_file(
            conn, SOURCE_PATH, source_label="tges",
            publication_label=SOURCE_EDITION, fiscal_year=FISCAL_YEAR,
            notes="Detail FY24 sheet; Calculated Per Pupil Amount column.",
        )
        load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)
        conn.commit()  # metadata/ledger rows are durable regardless of load outcome

        if conflicts:
            finish_load_run(conn, load_run_id, len(parsed), 0, len(parsed), 0, status="failed")
            conn.commit()
            print(f"spending FY{FISCAL_YEAR}: {len(conflicts)} duplicate row(s) disagree with "
                  f"their first-seen value (not the known benign duplicate); no rows written.",
                  file=sys.stderr)
            for c in conflicts:
                print(f"  {c}", file=sys.stderr)
            return 1

        conn.execute("DELETE FROM spending WHERE source_file_id = %s", (source_file_id,))

        rows_read = rows_selected = rows_rejected = rows_loaded = 0
        seen: set[str] = set()
        for district_code, district_name, county_code, county_name, per_pupil_amount, redirected in parsed:
            rows_read += 1
            if district_code is None or per_pupil_amount is None:
                rows_rejected += 1
                continue
            if district_code in seen:
                rows_rejected += 1  # benign confirmed-matching duplicate from pass 1
                continue
            seen.add(district_code)

            rows_selected += 1
            if not redirected:
                # Redirected rows carry the wrong (host) county for upsert
                # purposes -- the charter must already be registered
                # correctly from enrollment/aid/SPR.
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
                (district_code, FISCAL_YEAR, SOURCE_EDITION, per_pupil_amount,
                 DENOMINATOR_DEFINITION, source_file_id, load_run_id),
            )
            rows_loaded += 1

        finish_load_run(conn, load_run_id, rows_read, rows_selected, rows_rejected, rows_loaded)
        conn.commit()
        print(f"spending FY{FISCAL_YEAR}: read={rows_read} selected={rows_selected} "
              f"rejected={rows_rejected} loaded={rows_loaded} charter_host_county_redirects={redirected_count}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
