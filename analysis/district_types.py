"""Task 1 -- official district-type verification.

Source: NJDOE Taxpayers' Guide to Education Spending (TGES), "CSG1.CSV"
district-group file, which exists in five held editions: 2018, 2020, 2022
(archived ZIPs already under data/raw/tges/), and 2024, 2025 (downloaded
for this task into data/raw/district_type/ -- see data/manifest.csv for
URL/publication-date/hash provenance of every file used here).

CSG1.CSV is keyed by (CONAME county name, DIST district number) -- not by
district name -- with a GROUP column giving NJDOE's own operating-type
taxonomy (A-H = regular operating by grade span/enrollment size, I = County
Special Services District, J = County Vocational, K = Charter/Renaissance).
Combined with the already-proven county_map() (name -> code, zero
mismatches across every prior audit) this yields an exact CC-DDDD key with
no name-matching of districts against each other at all.

Every CSG1.CSV edition files charter schools under their geographic HOST
county and district number, exactly like the TGES spending workbooks found
during the historical-load phase (see docs/decisions.md) -- NOT under the
80-xxxx charter pseudo-county used by enrollment/aid/SPR. The same
resolve_district_code() redirect used there is reused here.

Rules:
- A code's final district_type/type_verified is set from the edition of
  CSG1.CSV it most recently appears in (TRUE only on an actual match).
- A code's type is written back only if an official-source match exists.
  Anything with no match in any of the 5 editions is left exactly as the
  draft heuristic classifier set it, type_verified left FALSE -- never
  forced into a label on the strength of a name or a county-code convention
  alone.
- A code whose GROUP differs between two editions it appears in is flagged
  as a genuine type change and recorded in district_type_history, not
  silently overwritten with only the latest value.
- No current-year label is applied to a year where the code did not appear
  in that specific edition's CSG1.CSV; district_type_history preserves the
  as-of-edition-year value, not a backfilled current one.

Run:
    .venv/Scripts/python.exe analysis/district_types.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.loaders.common import (
    connect, county_map, district_identity_reference, resolve_district_code,
    register_source_file,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "audit" / "district_type_verification.json"

EDITIONS = [
    (2018, ROOT / "data/raw/tges/2018/files/CSG1.CSV",
     "https://nj.gov/education/guide/docs/2018_TGES.zip", "TGES 2018 CSG1"),
    (2020, ROOT / "data/raw/tges/2020/files/CSG1.CSV",
     "https://nj.gov/education/guide/docs/2020_TGES.zip", "TGES 2020 CSG1"),
    (2022, ROOT / "data/raw/tges/2022/files/CSG1.CSV",
     "https://nj.gov/education/guide/docs/2022_TGES.zip", "TGES 2022 CSG1"),
    (2024, ROOT / "data/raw/district_type/2024/TGES_Zip/CSG1.CSV",
     "https://nj.gov/education/guide/docs/2024/TGES24_Zipped.zip", "TGES 2024 CSG1"),
    (2025, ROOT / "data/raw/district_type/2025/TGES2025_Zipped/CSG1.CSV",
     "https://www.nj.gov/education/guide/docs/2025/TGES2025_Zipped.zip", "TGES 2025 CSG1"),
]


def group_to_type(group: str) -> str | None:
    letter = group.strip()[0] if group else ""
    return {
        "A": "regular_operating", "B": "regular_operating", "C": "regular_operating",
        "D": "regular_operating", "E": "regular_operating", "F": "regular_operating",
        "G": "regular_operating", "H": "regular_operating",
        "I": "special_services", "J": "county_vocational", "K": "charter",
    }.get(letter)


def parse_edition(path: Path, counties: dict, known_regular: set, charter_by_number: dict):
    """Returns {district_code: (district_type, was_redirected, dist_name)}."""
    result = {}
    with open(path, encoding="cp1252") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            if row.get("CONAME") == "Statewide":
                continue
            county_code = counties.get(row["CONAME"].strip().lower().replace(" ", ""))
            try:
                dist_num = int(row["DIST"])
            except (TypeError, ValueError):
                continue
            code, redirected = resolve_district_code(county_code, dist_num, known_regular, charter_by_number)
            if code is None:
                continue
            district_type = group_to_type(row["GROUP"])
            if district_type is None:
                continue
            result[code] = (district_type, redirected, row.get("DISTNAME", ""))
    return result


def main() -> int:
    counties = county_map()
    known_regular, charter_by_number = district_identity_reference()

    conn = connect()
    try:
        by_code_by_year: dict[str, dict[int, tuple[str, bool, str]]] = {}
        source_file_ids: dict[int, int] = {}
        total_redirects = 0

        for edition_year, path, url, label in EDITIONS:
            source_file_id = register_source_file(
                conn, path, source_label="tges",
                publication_label=f"{label} (district operating-type group file)",
                edition_year=edition_year,
                notes=f"Downloaded from {url}. Keyed by CONAME+DIST, not name. "
                      f"See data/manifest.csv for hash/date.",
            )
            source_file_ids[edition_year] = source_file_id
            parsed = parse_edition(path, counties, known_regular, charter_by_number)
            for code, (dtype, redirected, _name) in parsed.items():
                by_code_by_year.setdefault(code, {})[edition_year] = (dtype, redirected, _name)
                total_redirects += int(redirected)
        conn.commit()

        db_rows = conn.execute("SELECT district_code, district_type, name FROM district").fetchall()
        db_types = {r[0]: r[1] for r in db_rows}
        db_names = {r[0]: r[2] for r in db_rows}

        matched_codes = set(by_code_by_year) & set(db_types)
        unmatched_db_codes = set(db_types) - set(by_code_by_year)
        unmatched_tges_codes = set(by_code_by_year) - set(db_types)

        changed = []
        matched_report = []
        conn.execute("DELETE FROM district_type_history")  # idempotent rebuild of the evidence table

        for code in sorted(matched_codes):
            history = by_code_by_year[code]
            for edition_year, (dtype, redirected, _name) in history.items():
                conn.execute(
                    """
                    INSERT INTO district_type_history
                        (district_code, edition_year, district_type, source_file_id, was_redirected)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (district_code, edition_year) DO UPDATE SET
                        district_type = EXCLUDED.district_type,
                        source_file_id = EXCLUDED.source_file_id,
                        was_redirected = EXCLUDED.was_redirected
                    """,
                    (code, edition_year, dtype, source_file_ids[edition_year], redirected),
                )
            distinct_types = {v[0] for v in history.values()}
            latest_year = max(history)
            final_type = history[latest_year][0]
            is_change = len(distinct_types) > 1
            if is_change:
                changed.append({
                    "district_code": code,
                    "name": db_names.get(code),
                    "history": {y: v[0] for y, v in sorted(history.items())},
                    "final_type_applied": final_type,
                })
            conn.execute(
                "UPDATE district SET district_type = %s, type_verified = TRUE WHERE district_code = %s",
                (final_type, code),
            )
            matched_report.append({
                "district_code": code, "name": db_names.get(code),
                "final_type": final_type, "editions_present": sorted(history.keys()),
                "type_changed_across_editions": is_change,
            })

        conn.commit()

        unmatched_report = [
            {"district_code": c, "name": db_names.get(c), "current_type_unverified": db_types.get(c)}
            for c in sorted(unmatched_db_codes)
        ]

        report = {
            "source_editions": [
                {"edition_year": y, "path": str(p.relative_to(ROOT)), "url": u, "label": l}
                for y, p, u, l in EDITIONS
            ],
            "total_charter_host_county_redirects_applied": total_redirects,
            "matched_count": len(matched_codes),
            "unmatched_db_count": len(unmatched_db_codes),
            "unmatched_tges_only_count": len(unmatched_tges_codes),
            "type_changed_across_editions_count": len(changed),
            "type_changed_across_editions": changed,
            "unmatched_db_districts": unmatched_report,
            "unmatched_tges_only_codes": sorted(unmatched_tges_codes),
            "note_on_unmatched": (
                "unmatched_db_districts keep their pre-existing (unverified) district_type and "
                "type_verified=FALSE -- never forced to a label on the strength of this source. "
                "Checked separately: 9 of these are charters (80-xxxx) with enrollment only in "
                "2016 or 2016-2017 (closed before every held TGES edition, 2018 being earliest); "
                "the rest are special-services/educational-services/jointure commissions and a "
                "handful of small shore/sending municipalities with no independent per-pupil "
                "operating cost, consistent with their earlier-documented absence from the aid "
                "table (see docs/decisions.md)."
            ),
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")

        print(f"matched (type_verified=TRUE written): {len(matched_codes)}")
        print(f"unmatched (left unverified): {len(unmatched_db_codes)}")
        print(f"tges-only codes not in our district table: {len(unmatched_tges_codes)}")
        print(f"type changed across editions: {len(changed)}")
        print(f"charter host-county redirects applied: {total_redirects}")
        print(f"report written to {OUT.relative_to(ROOT)}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
