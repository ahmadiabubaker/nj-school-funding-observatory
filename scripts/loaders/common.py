"""Shared helpers for source loaders: provenance, district keys, DB access.

Reuses the same key()/norm()/num()/county_map() conventions as
scripts/audit_coverage.py and scripts/audit_aid_categories.py so loader
output is consistent with the already-reproduced audit numbers.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import psycopg
from dotenv import load_dotenv
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent.parent
RAW = ROOT / "data" / "raw"

load_dotenv(ROOT / ".env")


def connect() -> psycopg.Connection:
    database_url = os.environ["DATABASE_URL"]
    conn = psycopg.connect(database_url)
    conn.autocommit = False
    return conn


def script_version() -> str:
    """Short git hash if available, else 'unversioned' (no .git yet / dirty tree)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=5,
        )
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception:
        pass
    return "unversioned"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


VALID_COUNTY_CODES = set(range(1, 42)) | {80}  # 01-41 regular counties, 80 = charter pseudo-county


def key(county: object, district: object) -> Optional[str]:
    """Unified district-key parser: accepts county codes 01-41 and the
    charter pseudo-county 80 (SPR, and some enrollment/aid files, include
    charters under county 80 -- a prior audit helper silently dropped them
    by only accepting 1-41; do not reintroduce that gap)."""
    try:
        co, dist = int(county), int(district)
    except (TypeError, ValueError):
        return None
    if not (co in VALID_COUNTY_CODES and 1 <= dist <= 9999):
        return None
    return f"{co:02d}-{dist:04d}"


def num(value: object) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip().replace(",", "").replace("$", ""))
    except (TypeError, ValueError):
        return None


def norm(value: object) -> str:
    return re.sub("[^a-z0-9]", "", str(value or "").lower())


def county_map() -> dict[str, int]:
    path = RAW / "enrollment/2024-25/files/enrollment_2425.xlsx"
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["District"]
    mapping = {
        norm(row[1]): int(row[0])
        for row in ws.iter_rows(min_row=4, values_only=True)
        if row[0] and row[1] and str(row[0]).strip().isdigit()
    }
    wb.close()
    return mapping


_IDENTITY_REFERENCE_CACHE: Optional[tuple[set[str], dict[str, str]]] = None

_DISTRICT_SHEET_ENROLLMENT_YEARS = (
    "2019-20", "2020-21", "2021-22", "2022-23", "2023-24", "2024-25",
)
_SCHOOL_LEVEL_ENROLLMENT_YEARS = ("2015-16", "2016-17", "2017-18", "2018-19")


def _add_identity_rows(rows, co_idx, dist_idx, known_regular, charter_by_number):
    for row in rows:
        co_val = row[co_idx] if co_idx < len(row) else None
        if not co_val or not str(co_val).strip().isdigit():
            continue
        co = int(co_val)
        try:
            dist = int(row[dist_idx]) if dist_idx < len(row) else None
        except (TypeError, ValueError):
            continue
        if dist is None:
            continue
        padded = f"{dist:04d}"
        code = f"{co:02d}-{padded}"
        if co == 80:
            charter_by_number[padded] = code
        else:
            known_regular.add(code)


def district_identity_reference() -> tuple[set[str], dict[str, str]]:
    """Known regular district codes (county 01-41) and a charter-number ->
    true-code map (county 80), built by UNIONING every available enrollment
    year (2015-16 through 2024-25), not just the latest one.

    Every TGES audited spending detail workbook checked for FY2016 through
    FY2024 lists charter schools under their geographic HOST county (e.g.
    "Camden") rather than the charter pseudo-county 80 used by enrollment,
    aid and SPR. Deriving a district code from (host county, district
    number) there produces a code that was never a real district -- e.g.
    "07-6067" for a Camden-hosted charter whose actual identity everywhere
    else is "80-6067" -- so its spending data would silently fail to join to
    that charter's own enrollment/aid/outcome rows, parked instead under a
    bogus Camden County entry. resolve_district_code() below detects and
    redirects this specific, confirmed pattern; aid files checked for the
    same years showed zero such rows (consistent with the separately
    documented finding that charter aid is not in these files at all).

    A single reference year is NOT enough: a charter that closed before
    2024-25 (confirmed case: "Kingdom Cs Of Leadership", district 6067,
    last seen in FY2018/FY2019 spending data) does not appear in the 2024-25
    master at all, so a 2024-25-only charter map would fail to redirect its
    older rows. Unioning every enrollment year closes that gap for any
    charter that was open at some point between 2015-16 and 2024-25.
    Cached at module level -- this is called once per loader process, not
    once per row."""
    global _IDENTITY_REFERENCE_CACHE
    if _IDENTITY_REFERENCE_CACHE is not None:
        return _IDENTITY_REFERENCE_CACHE

    from scripts.audit_coverage import find_header, col  # generic header finder, proven against these files

    known_regular: set[str] = set()
    charter_by_number: dict[str, str] = {}

    for year in _DISTRICT_SHEET_ENROLLMENT_YEARS:
        path = next((RAW / "enrollment" / year / "files").glob("*.xlsx"))
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb["District"]
        rows = list(ws.iter_rows(min_row=4, values_only=True))
        wb.close()
        _add_identity_rows(rows, 0, 2, known_regular, charter_by_number)

    for year in _SCHOOL_LEVEL_ENROLLMENT_YEARS:
        path = next((RAW / "enrollment" / year / "files").glob("*.xlsx"))
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        first_rows = list(ws.iter_rows(max_row=4, values_only=True))
        header_row, names = find_header(first_rows, ("county", "dist"))
        ci = col(names, "countyid", "county_id")
        di = col(names, "distid", "dist_id")
        rows = list(ws.iter_rows(min_row=header_row + 1, values_only=True))
        wb.close()
        _add_identity_rows(rows, ci, di, known_regular, charter_by_number)

    _IDENTITY_REFERENCE_CACHE = (known_regular, charter_by_number)
    return _IDENTITY_REFERENCE_CACHE


def resolve_district_code(
    county: object, district: object,
    known_regular: set[str], charter_by_number: dict[str, str],
) -> tuple[Optional[str], bool]:
    """Resolve a (county, district-number) pair to a district code, applying
    the charter host-county redirect documented on district_identity_reference()
    above. Returns (resolved_code, was_redirected) -- was_redirected is True
    only when the primary geo-derived key was NOT a known regular district
    and the district number matched a known charter, so callers can count
    and report every redirect rather than have it happen invisibly."""
    primary = key(county, district)
    if primary is None:
        return None, False
    if primary in known_regular or primary.startswith("80-"):
        return primary, False
    try:
        padded = f"{int(district):04d}"
    except (TypeError, ValueError):
        return primary, False
    if padded in charter_by_number:
        return charter_by_number[padded], True
    return primary, False


_PCT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*%?\s*$")


def parse_pct(value: object) -> Optional[float]:
    """Parse '39.8%' or '46.8' or 46.8 into a 0-100 float. None if unparseable."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    m = _PCT_RE.match(str(value))
    if not m:
        return None
    return float(m.group(1))


SUPPRESSION_TOKENS = {"<10%", "fewer than 10 testers", "*", "n"}


def parse_rate(raw: object) -> tuple[Optional[float], Optional[str]]:
    """Return (parsed_rate, suppression_reason) for a published math-rate cell."""
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return None, "<blank>"
    text = str(raw).strip()
    # Match complete tokens. Stripping punctuation would make "<10%" collide
    # with a real numeric score of 10%.
    if text.casefold() in SUPPRESSION_TOKENS:
        return None, text
    pct = parse_pct(text)
    if pct is None:
        return None, text
    return pct, None


@dataclass
class LoadRunHandle:
    load_run_id: int
    source_file_id: int


def register_source_file(
    conn: psycopg.Connection,
    path: Path,
    source_label: str,
    publication_label: str,
    school_year_end: Optional[int] = None,
    fiscal_year: Optional[int] = None,
    edition_year: Optional[int] = None,
    notes: str = "",
) -> int:
    rel = str(path.relative_to(ROOT))
    digest = sha256_of(path)
    row = conn.execute(
        """
        INSERT INTO source_file
            (relative_path, sha256, source_label, publication_label,
             school_year_end, fiscal_year, edition_year, notes)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (sha256) DO UPDATE SET relative_path = EXCLUDED.relative_path
        RETURNING source_file_id
        """,
        (rel, digest, source_label, publication_label, school_year_end,
         fiscal_year, edition_year, notes),
    ).fetchone()
    return row[0]


def start_load_run(conn: psycopg.Connection, source_file_id: int, script_name: str) -> int:
    row = conn.execute(
        """
        INSERT INTO load_run (source_file_id, script_name, script_version, status)
        VALUES (%s, %s, %s, 'running')
        RETURNING load_run_id
        """,
        (source_file_id, script_name, script_version()),
    ).fetchone()
    return row[0]


def finish_load_run(
    conn: psycopg.Connection,
    load_run_id: int,
    rows_read: int,
    rows_selected: int,
    rows_rejected: int,
    rows_loaded: int,
    status: str = "succeeded",
) -> None:
    conn.execute(
        """
        UPDATE load_run
        SET ended_at = now(), status = %s,
            rows_read = %s, rows_selected = %s, rows_rejected = %s, rows_loaded = %s
        WHERE load_run_id = %s
        """,
        (status, rows_read, rows_selected, rows_rejected, rows_loaded, load_run_id),
    )


def upsert_district(conn: psycopg.Connection, district_code: str, name: str,
                     county_code: str, county_name: Optional[str],
                     source_file_id: int) -> None:
    conn.execute(
        """
        INSERT INTO district (district_code, name, county_code, county_name,
                               district_type, type_verified, first_seen_source_file_id)
        VALUES (%s, %s, %s, %s, 'unclassified', FALSE, %s)
        ON CONFLICT (district_code) DO NOTHING
        """,
        (district_code, name, county_code, county_name, source_file_id),
    )
