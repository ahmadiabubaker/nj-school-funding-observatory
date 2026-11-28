"""Load 2024-25 SPR district demographics and grade 3-8 math outcomes
(school_year=2025).

Both sheets contain SchoolYear-stamped historical rows (2020-21/2021-22
through 2024-25). Filter to SchoolYear == '2024-25' only: earlier years get
their own dedicated SPR workbooks loaded by separate scripts, and loading
the embedded duplicates here would collide with those on the same
(district_code, school_year, ...) unique keys.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from openpyxl import load_workbook

from scripts.loaders.common import (
    connect, register_source_file, start_load_run, finish_load_run,
    upsert_district, key, parse_pct, parse_rate, num, RAW,
)

SCHOOL_YEAR = 2025
TARGET_SCHOOL_YEAR_LABEL = "2024-25"
SOURCE_PATH = RAW / "spr" / "2024-25" / "spr_2024-25_district_state_detail.xlsx"

DEMOGRAPHIC_SHEET = "EnrollmentTrendsByStudentGroup"
MATH_SHEET = "MathPerformancebyTest"
GRADE_LABELS = {f"Grade {g}": g for g in range(3, 9)}


def load_demographics(conn, source_file_id: int, load_run_id: int) -> tuple[int, int, int, int]:
    wb = load_workbook(SOURCE_PATH, read_only=True, data_only=True)
    ws = wb[DEMOGRAPHIC_SHEET]
    conn.execute(
        "DELETE FROM district_demographic WHERE source_file_id = %s", (source_file_id,)
    )
    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    for row in ws.iter_rows(min_row=5, values_only=True):
        rows_read += 1
        county_code, county_name, district_code_raw, district_name, school_year_label = row[0:5]
        if school_year_label != TARGET_SCHOOL_YEAR_LABEL:
            continue
        district_code = key(county_code, district_code_raw)
        if district_code is None:
            rows_rejected += 1
            continue
        rows_selected += 1
        low_income_raw, disability_raw, english_learner_raw = row[8], row[9], row[10]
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
            (district_code, SCHOOL_YEAR, low_income_raw, parse_pct(low_income_raw),
             disability_raw, parse_pct(disability_raw),
             english_learner_raw, parse_pct(english_learner_raw),
             source_file_id, load_run_id),
        )
        rows_loaded += 1
    wb.close()
    return rows_read, rows_selected, rows_rejected, rows_loaded


def load_math(conn, source_file_id: int, load_run_id: int) -> tuple[int, int, int, int]:
    wb = load_workbook(SOURCE_PATH, read_only=True, data_only=True)
    ws = wb[MATH_SHEET]
    conn.execute(
        "DELETE FROM assessment_math_grade WHERE source_file_id = %s", (source_file_id,)
    )
    rows_read = rows_selected = rows_rejected = rows_loaded = 0
    for row in ws.iter_rows(min_row=5, values_only=True):
        rows_read += 1
        county_code, county_name, district_code_raw, district_name, school_year_label, \
            grade_test, student_group = row[0:7]
        if school_year_label != TARGET_SCHOOL_YEAR_LABEL:
            continue
        if student_group != "All Students":
            continue
        grade = GRADE_LABELS.get(grade_test)
        if grade is None:
            continue
        district_code = key(county_code, district_code_raw)
        if district_code is None:
            rows_rejected += 1
            continue
        rows_selected += 1
        valid_scores_raw, _mean_scaled, proficiency_raw = row[7], row[8], row[9]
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
            (district_code, SCHOOL_YEAR, grade, "All Students",
             str(proficiency_raw) if proficiency_raw is not None else None,
             str(valid_scores_raw) if valid_scores_raw is not None else None,
             parsed_rate, valid_scores, suppression_reason,
             source_file_id, load_run_id),
        )
        rows_loaded += 1
    wb.close()
    return rows_read, rows_selected, rows_rejected, rows_loaded


def main() -> int:
    conn = connect()
    try:
        source_file_id = register_source_file(
            conn, SOURCE_PATH, source_label="spr",
            publication_label="2024-25", school_year_end=SCHOOL_YEAR,
            notes="District/state detail workbook; filtered to SchoolYear=2024-25 only.",
        )
        load_run_id = start_load_run(conn, source_file_id, Path(__file__).name)

        d_read, d_sel, d_rej, d_loaded = load_demographics(conn, source_file_id, load_run_id)
        m_read, m_sel, m_rej, m_loaded = load_math(conn, source_file_id, load_run_id)

        finish_load_run(
            conn, load_run_id,
            rows_read=d_read + m_read, rows_selected=d_sel + m_sel,
            rows_rejected=d_rej + m_rej, rows_loaded=d_loaded + m_loaded,
        )
        conn.commit()
        print(f"demographics {SCHOOL_YEAR}: read={d_read} selected={d_sel} "
              f"rejected={d_rej} loaded={d_loaded}")
        print(f"math grades {SCHOOL_YEAR}: read={m_read} selected={m_sel} "
              f"rejected={m_rej} loaded={m_loaded}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
