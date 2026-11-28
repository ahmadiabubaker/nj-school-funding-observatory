"""Task 5 -- feature availability table.

States the source table, source year, and publication timing of every
proposed predictor relative to the outcome year. SPR demographics and the
test-grade pattern arrive with the outcome; audited spending can also be
published after the assessment despite its prior fiscal-year label. Checks
the exported aid fiscal-year lag and the spending view's fiscal-year lag.

Run:
    .venv/Scripts/python.exe analysis/features.py
"""

from __future__ import annotations

import json
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.loaders.common import connect

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "audit" / "feature_availability.json"
DATASET = ROOT / "data" / "audit" / "analysis_dataset.csv"

FEATURE_TABLE = [
    {
        "feature": "low_income_pct",
        "source_table": "district_demographic",
        "source_year_relative_to_outcome": "same school_year as outcome",
        "publication_timing": "Published in the same SPR workbook/release as the math outcome for that year.",
        "retrospective": True,
    },
    {
        "feature": "english_learner_pct",
        "source_table": "district_demographic",
        "source_year_relative_to_outcome": "same school_year as outcome",
        "publication_timing": "Published in the same SPR workbook/release as the math outcome for that year.",
        "retrospective": True,
    },
    {
        "feature": "disability_pct",
        "source_table": "district_demographic",
        "source_year_relative_to_outcome": "same school_year as outcome",
        "publication_timing": "Published in the same SPR workbook/release as the math outcome for that year.",
        "retrospective": True,
    },
    {
        "feature": "total_enrollment",
        "source_table": "enrollment",
        "source_year_relative_to_outcome": "same school_year as outcome",
        "publication_timing": "NJDOE Fall enrollment count for the same school year as the outcome; published in fall, before the spring assessment, so it genuinely precedes the outcome within the school year even though both share the same school_year label.",
        "retrospective": False,
    },
    {
        "feature": "aid_per_pupil_prior_year",
        "source_table": "state_aid via v_aid_per_pupil",
        "source_year_relative_to_outcome": "fiscal_year = outcome school_year MINUS 1; denominator is that prior year's fall enrollment",
        "publication_timing": "The accounting year precedes the outcome year. Publication dates of the specific aid revisions loaded have not been verified for prospective use.",
        "retrospective": True,
    },
    {
        "feature": "spending_per_pupil_prior_year",
        "source_table": "spending via v_district_year",
        "source_year_relative_to_outcome": "fiscal_year = outcome school_year MINUS 1",
        "publication_timing": "The accounting year precedes the outcome year, but publication can follow the assessment. NJDOE released the 2025 TGES, which reports FY2024 actual spending, on December 9, 2025, after the spring 2025 assessment.",
        "source_url": "https://www.nj.gov/education/news/2025/MurphyAdministrationAnnounces2025TaxpayersGuideToEducationSpending.pdf",
        "retrospective": True,
    },
    {
        "feature": "reported_test_grade_pattern",
        "source_table": "assessment_math_grade via v_cohort_eligibility",
        "source_year_relative_to_outcome": "same school_year as outcome",
        "publication_timing": "Derived from which grade 3-8 test rows the district reported, including suppressed rows; available with the outcome release. Use as a grade-composition adjustment, not as a prospective predictor.",
        "retrospective": True,
    },
]


def verify_prior_year_lag(conn) -> dict:
    """Actually check the lag in v_district_year's live rows, rather than
    trusting the view's own comment. For every row where
    spending_fiscal_year_prior_year is populated, confirm it equals
    school_year - 1 for every single row (not a sample)."""
    rows = conn.execute("""
        SELECT school_year, spending_fiscal_year_prior_year, COUNT(*)
        FROM v_district_year
        WHERE spending_fiscal_year_prior_year IS NOT NULL
        GROUP BY school_year, spending_fiscal_year_prior_year
        ORDER BY school_year
    """).fetchall()
    violations = [r for r in rows if r[1] != r[0] - 1]
    return {
        "checked_groups": len(rows),
        "violations": [{"school_year": r[0], "spending_fiscal_year_prior_year": r[1], "count": r[2]} for r in violations],
        "lag_confirmed_for_every_group": len(violations) == 0,
        "detail": [{"school_year": r[0], "spending_fiscal_year_prior_year": r[1], "row_count": r[2]} for r in rows],
    }


def verify_dataset_aid_lag() -> dict:
    """Check the exported feature's fiscal year, including every populated row."""
    violations = []
    populated = 0
    with DATASET.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            source_year = row["aid_fiscal_year_prior_year"]
            if not source_year:
                continue
            populated += 1
            if int(source_year) != int(row["school_year"]) - 1:
                violations.append({"district_code": row["district_code"],
                                   "school_year": row["school_year"],
                                   "aid_fiscal_year_prior_year": source_year})
    return {"populated_rows_checked": populated, "violations": violations,
            "lag_confirmed": not violations}


def main() -> int:
    conn = connect()
    try:
        lag_check = verify_prior_year_lag(conn)
        aid_lag_check = verify_dataset_aid_lag()
        report = {
            "feature_table": FEATURE_TABLE,
            "prior_year_lag_verification": lag_check,
            "prior_year_aid_lag_verification": aid_lag_check,
            "retrospective_disclosure": (
                "This analysis is RETROSPECTIVE, not predictive-in-advance. Same-year SPR "
                "demographics and the reported test-grade pattern arrive with the outcome. "
                "Prior-year accounting labels do not prove prior publication: FY2024 audited "
                "spending was published in the December 9, 2025 TGES, after spring 2025 testing. "
                "Publication timing of loaded aid revisions has not been verified for every year."
            ),
            "limitations": {
                "grade_span_differences": (
                    "Not every district serves grades 3-8 -- K-6, K-8, and 7-12/9-12 districts "
                    "exist (see the official TGES operating-type groups in "
                    "data/audit/district_type_verification.json). grades_reported in "
                    "v_cohort_eligibility may be lower than 6 for these by design. The exact "
                    "reported_test_grade_pattern is exported for model adjustment, and the "
                    "all-six-reported-grades subset should be evaluated separately. Comparing "
                    "weighted rates across different grade patterns compares different tested populations."
                ),
                "algebra_i_displacement": (
                    "Some 8th graders take Algebra I (a separate MathPerformancebyTest row, not "
                    "counted as a Grade 8 cell) instead of Grade 8 math, which the project's "
                    "source audit (docs/data_evaluation.md) already flagged as a plausible "
                    "contributor to the statewide grade-8 valid-score gap seen in cohort_bias.json "
                    "(44,254 valid scores at grade 8 vs ~89,000-93,000 at other grades in 2025). "
                    "This is not quantified here as a causal share of the gap."
                ),
                "no_causal_claims": (
                    "Nothing in this phase's output should be read as a causal effect of funding "
                    "on outcomes. All relationships reported are descriptive/associational."
                ),
            },
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Feature availability table written to {OUT.relative_to(ROOT)}")
        print(f"Prior-year spending lag confirmed for every group: {lag_check['lag_confirmed_for_every_group']}")
        print(f"Prior-year aid lag confirmed for exported rows: {aid_lag_check['lag_confirmed']}")
        if lag_check["violations"]:
            print("VIOLATIONS FOUND:", lag_check["violations"])
        if aid_lag_check["violations"]:
            print("AID LAG VIOLATIONS FOUND:", aid_lag_check["violations"])
        return int(bool(lag_check["violations"] or aid_lag_check["violations"]))
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
