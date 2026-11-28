"""Load SPR district demographics and grade 3-8 math outcomes for 2018-19,
2021-22, 2022-23, and 2023-24 (school_year 2019, 2022, 2023, 2024).
2024-25 is loaded separately by load_spr_2025.py.

Unlike the 2024-25 combined workbook, these are single-year files with no
SchoolYear column and no embedded historical rows -- every row belongs to
the file's own year, so there is nothing to filter on that axis.

Column layout, verified directly against each workbook:

Demographics (EnrollmentTrendsByStudentGroup): CountyCode/CountyName/
DistrictCode/DistrictName are always columns 0-3. 2018-19 has no
Non-Binary/Undesignated Gender column; 2021-22 onward does, shifting every
later field right by one:
  2018-19:                     low_income=6, disability=7, english_learner=8
  2021-22, 2022-23, 2023-24:   low_income=7, disability=8, english_learner=9

Math (MathPerformanceByGradeTest -- the older sheet name; 2024-25 renamed it
MathPerformancebyTest): CountyCode/CountyName/DistrictCode/DistrictName are
columns 0-3 in every year; Grade(/Subject) is column 4, Student Group is
column 5, Valid Scores is column 6 in every year. The subgroup value for
"all students" is "Districtwide" in these files (not "All Students" as in
2024-25) -- translated to "All Students" on write so every year's rows are
queryable the same way. Grade labels here are zero-padded ("Grade 03"), vs
unpadded ("Grade 3") in 2024-25 -- a regex handles both. The proficiency-rate
column position differs by year (docs/data_evaluation.md #1):
  2018-19:                     proficiency column = "MetExceed" at index 13
  2021-22, 2022-23, 2023-24:   proficiency column = "% testers met or
                                exceeded expectations" at index 14
Both carry suppression tokens ('*', 'N') that scripts/loaders/common.py's
parse_rate() already recognizes.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, key, parse_pct, parse_rate, num, RAW,
)

# year -> (school_year, demographic_sheet_indices, proficiency_col_index)
YEAR_SPECS = {
    "2018-19": {"school_year": 2019, "low_income": 6, "disability": 7, "english_learner": 8,
                "proficiency_idx": 13},
    "2021-22": {"school_year": 2022, "low_income": 7, "disability": 8, "english_learner": 9,
                "proficiency_idx": 14},
    "2022-23": {"school_year": 2023, "low_income": 7, "disability": 8, "english_learner": 9,
                "proficiency_idx": 14},
    "2023-24": {"school_year": 2024, "low_income": 7, "disability": 8, "english_learner": 9,
                "proficiency_idx": 14},
}

DEMOGRAPHIC_SHEET = "EnrollmentTrendsByStudentGroup"
MATH_SHEET = "MathPerformanceByGradeTest"
GRADE_RE = re.compile(r"^Grade\s*0?([3-8])$", re.IGNORECASE)
SOURCE_GRADE_GROUP = "Districtwide"


def source_path(year: str) -> Path:
    return RAW / "spr" / year / f"spr_{year}_district_state_detail.xlsx"


def load_demographics(conn, year: str, spec: dict, source_file_id: int, load_run_id: int) -> tuple[int, int, int, int]:
    school_year = spec["school_year"]
    wb = load_workbook(source_path(year), read_only=True, data_only=True)
    ws = wb[DEMOGRAPHIC_SHEET]
    conn.execute("DELETE FROM district_demographic WHERE source_file_id = %s", (source_file_id,))

    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        rows_read += 1
        county_code, county_name, district_code_raw, district_name = row[0:4]
        district_code = key(county_code, district_code_raw)
        if district_code is None:
            rows_rejected += 1
            continue
        rows_selected += 1
        low_income_raw = row[spec["low_income"]]
        disability_raw = row[spec["disability"]]
        english_learner_raw = row[spec["english_learner"]]
        upsert_district(conn, district_code, district_name, str(county_code).zfill(2),
                         county_name, source_file_id)
        conn.execute(
            """
            INSERT INTO district_demographic
                (district_code, school_year, low_income_raw, low_income_pct,
                 disability_raw, disability_pct, english_learner_raw, english_learner_pct,
                 source_file_id, load_run_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (district_code, school_year) DO UPDATE SET
                low_income_raw = EXCLUDED.low_income_raw,
                low_income_pct = EXCLUDED.low_income_pct,
                disability_raw = EXCLUDED.disability_raw,
                disability_pct = EXCLUDED.disability_pct,
                english_learner_raw = EXCLUDED.english_learner_raw,
                english_learner_pct = EXCLUDED.english_learner_pct,
                source_file_id = EXCLUDED.source_file_id,
                load_run_id = EXCLUDED.load_run_id
            """,
            (district_code, school_year, low_income_raw, parse_pct(low_income_raw),
             disability_raw, parse_pct(disability_raw),
             english_learner_raw, parse_pct(english_learner_raw),
             source_file_id, load_run_id),
        )
        rows_loaded += 1
    wb.close()
    return rows_read, rows_selected, rows_rejected, rows_loaded


def load_math(conn, year: str, spec: dict, source_file_id: int, load_run_id: int) -> tuple[int, int, int, int]:
    school_year = spec["school_year"]
    proficiency_idx = spec["proficiency_idx"]
    wb = load_workbook(source_path(year), read_only=True, data_only=True)
    ws = wb[MATH_SHEET]
    conn.execute("DELETE FROM assessment_math_grade WHERE source_file_id = %s", (source_file_id,))

    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        rows_read += 1
        county_code, county_name, district_code_raw, district_name, grade_label, student_group = row[0:6]
        if student_group != SOURCE_GRADE_GROUP:
            continue
        m = GRADE_RE.match(str(grade_label or "").strip())
        if not m:
            continue  # Algebra I/II, Geometry -- not a grade 3-8 cell
        grade = int(m.group(1))
        district_code = key(county_code, district_code_raw)
        if district_code is None:
            rows_rejected += 1
            continue
        rows_selected += 1
        valid_scores_raw = row[6]
        proficiency_raw = row[proficiency_idx] if proficiency_idx < len(row) else None
        parsed_rate, suppression_reason = parse_rate(proficiency_raw)
        valid_scores = int(num(valid_scores_raw)) if num(valid_scores_raw) is not None else None
        upsert_district(conn, district_code, district_name, str(county_code).zfill(2),
                         county_name, source_file_id)
        conn.execute(
            """
            INSERT INTO assessment_math_grade
                (district_code, school_year, grade, subgroup,
                 raw_rate_text, raw_valid_scores_text, parsed_rate, valid_scores,
                 suppression_reason, source_file_id, load_run_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (district_code, school_year, grade, subgroup) DO UPDATE SET
                raw_rate_text = EXCLUDED.raw_rate_text,
                raw_valid_scores_text = EXCLUDED.raw_valid_scores_text,
                parsed_rate = EXCLUDED.parsed_rate,
                valid_scores = EXCLUDED.valid_scores,
                suppression_reason = EXCLUDED.suppression_reason,
                source_file_id = EXCLUDED.source_file_id,
                load_run_id = EXCLUDED.load_run_id
            """,
            (district_code, school_year, grade, "All Students",
             str(proficiency_raw) if proficiency_raw is not None else None,
             str(valid_scores_raw) if valid_scores_raw is not None else None,
             parsed_rate, valid_scores, suppression_reason,
             source_file_id, load_run_id),
        )
        rows_loaded += 1
    wb.close()
    return rows_read, rows_selected, rows_rejected, rows_loaded


def load_year(conn, year: str) -> dict:
    spec = YEAR_SPECS[year]
    path = source_path(year)
    source_file_id = register_source_file(
        conn, path, source_label="spr",
        publication_label=year, school_year_end=spec["school_year"],
        notes="Single-year workbook, no SchoolYear column to filter on.",
    )
    load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)

    d_read, d_sel, d_rej, d_loaded = load_demographics(conn, year, spec, source_file_id, load_run_id)
    m_read, m_sel, m_rej, m_loaded = load_math(conn, year, spec, source_file_id, load_run_id)

    finish_load_run(
        conn, load_run_id,
        rows_read=d_read + m_read, rows_selected=d_sel + m_sel,
        rows_rejected=d_rej + m_rej, rows_loaded=d_loaded + m_loaded,
    )
    return {"demographics": (d_read, d_sel, d_rej, d_loaded), "math": (m_read, m_sel, m_rej, m_loaded)}


def main() -> int:
    conn = connect()
    try:
        for year in sorted(YEAR_SPECS):
            result = load_year(conn, year)
            conn.commit()
            d_read, d_sel, d_rej, d_loaded = result["demographics"]
            m_read, m_sel, m_rej, m_loaded = result["math"]
            school_year = YEAR_SPECS[year]["school_year"]
            print(f"demographics {year} (school_year={school_year}): "
                  f"read={d_read} selected={d_sel} rejected={d_rej} loaded={d_loaded}")
            print(f"math grades {year} (school_year={school_year}): "
                  f"read={m_read} selected={m_sel} rejected={m_rej} loaded={m_loaded}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
