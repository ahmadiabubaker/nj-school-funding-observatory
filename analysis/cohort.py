"""Task 2 -- district-year analysis table and cohort threshold assessment.

Reads from v_cohort_eligibility (db/migrations/004_cohort_eligibility_view.sql),
which already restricts to grade 3-8 All Students cells and requires
officially verified regular-operating status (Task 1) for the
`is_verified_regular_operating` flag -- this script does not re-derive any
of that, it only applies and assesses the inclusion threshold on top of it.

Threshold assessment is run ONLY on 2019, 2022, 2023 (the training years),
per instruction: do not peek at 2024/2025 to pick a threshold. The result
is written to data/audit/cohort_threshold_sensitivity.json and the final
rule chosen from it is recorded in docs/decisions.md by hand (this script
prints its recommendation but does not edit decisions.md itself).

Run:
    .venv/Scripts/python.exe analysis/cohort.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.loaders.common import connect

ROOT = Path(__file__).resolve().parent.parent
OUT_SENSITIVITY = ROOT / "data" / "audit" / "cohort_threshold_sensitivity.json"
OUT_DATASET = ROOT / "data" / "audit" / "analysis_dataset.csv"
OUT_EXCLUSION = ROOT / "data" / "audit" / "cohort_exclusion_audit.json"

DEVELOPMENT_YEARS = (2019, 2022, 2023)
CANDIDATE_SHARES = [0.0, 0.25, 0.40, 0.50, 0.60, 0.75, 1.0]
CANDIDATE_MIN_SCORES = [0, 50, 100, 150, 200]


def fetch_all(conn, sql, params=None):
    return conn.execute(sql, params or ()).fetchall()


def assess_thresholds(conn) -> dict:
    """For each (share, min_scores) candidate, compute cohort size, mean
    low-income share, and mean weighted math rate on development years only,
    joined to district_demographic for low-income context. This is purely
    descriptive sensitivity -- it does not fit or score any model."""
    rows = fetch_all(conn, """
        SELECT v.district_code, v.school_year, v.observed_grade_share, v.total_valid_scores,
               v.weighted_math_rate, dem.low_income_pct
        FROM v_cohort_eligibility v
        LEFT JOIN district_demographic dem
            ON dem.district_code = v.district_code AND dem.school_year = v.school_year
        WHERE v.is_verified_regular_operating
          AND v.school_year = ANY(%s)
    """, (list(DEVELOPMENT_YEARS),))

    results = []
    for share in CANDIDATE_SHARES:
        for min_scores in CANDIDATE_MIN_SCORES:
            included = [
                r for r in rows
                if r[2] is not None and r[3] is not None
                and r[2] >= share and r[3] >= min_scores
            ]
            n = len(included)
            if n == 0:
                results.append({"observed_grade_share_min": share, "min_valid_scores": min_scores,
                                 "n": 0, "mean_low_income_pct": None, "mean_weighted_math_rate": None})
                continue
            low_income_vals = [r[5] for r in included if r[5] is not None]
            rate_vals = [r[4] for r in included if r[4] is not None]
            results.append({
                "observed_grade_share_min": share,
                "min_valid_scores": min_scores,
                "n": n,
                "mean_low_income_pct": round(sum(low_income_vals) / len(low_income_vals), 3) if low_income_vals else None,
                "mean_weighted_math_rate": round(sum(rate_vals) / len(rate_vals), 3) if rate_vals else None,
            })
    return {"development_years": list(DEVELOPMENT_YEARS), "grid": results}


def build_analysis_dataset(conn, final_share: float, final_min_scores: int) -> list[dict]:
    """One row per (district_code, school_year) across ALL loaded years
    (2019, 2022-2025), with the frozen eligibility rule applied, suppression
    and coverage counts preserved (not collapsed), and core context features
    joined. This is the Task 2/6 analysis table."""
    rows = fetch_all(conn, """
        SELECT
            v.district_code, v.school_year, v.district_type, v.type_verified,
            v.grades_observed, v.grades_reported, v.observed_grade_share,
            v.total_valid_scores, v.weighted_math_rate, v.complete_grade_district,
            v.is_verified_regular_operating, v.reported_test_grade_pattern,
            dem.low_income_pct, dem.disability_pct, dem.english_learner_pct,
            e.total_enrollment,
            prior_aid.aid_per_pupil AS aid_per_pupil_prior_year,
            prior_aid.school_year AS aid_fiscal_year_prior_year,
            dy.spending_per_pupil_prior_year
        FROM v_cohort_eligibility v
        LEFT JOIN district_demographic dem
            ON dem.district_code = v.district_code AND dem.school_year = v.school_year
        LEFT JOIN enrollment e
            ON e.district_code = v.district_code AND e.school_year = v.school_year
        LEFT JOIN v_aid_per_pupil prior_aid
            ON prior_aid.district_code = v.district_code
            AND prior_aid.school_year = v.school_year - 1
        LEFT JOIN v_district_year dy
            ON dy.district_code = v.district_code AND dy.school_year = v.school_year
        ORDER BY v.school_year, v.district_code
    """)
    cols = ["district_code", "school_year", "district_type", "type_verified",
            "grades_observed", "grades_reported", "observed_grade_share",
            "total_valid_scores", "weighted_math_rate", "complete_grade_district",
            "is_verified_regular_operating", "reported_test_grade_pattern",
            "low_income_pct", "disability_pct",
            "english_learner_pct", "total_enrollment",
            "aid_per_pupil_prior_year", "aid_fiscal_year_prior_year",
            "spending_per_pupil_prior_year"]
    out = []
    for r in rows:
        d = dict(zip(cols, r))
        share_ok = d["observed_grade_share"] is not None and d["observed_grade_share"] >= final_share
        scores_ok = d["total_valid_scores"] is not None and d["total_valid_scores"] >= final_min_scores
        d["inclusive_eligible"] = bool(d["is_verified_regular_operating"] and share_ok and scores_ok)
        out.append(d)
    return out


def write_csv(rows: list[dict], path: Path) -> None:
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def exclusion_audit(conn, final_share: float, final_min_scores: int) -> dict:
    """Per-year breakdown of WHY a district is excluded from the inclusive
    cohort, plus a side-by-side comparison against the stricter
    all-grades-observed (complete-grade) cohort, so selection against
    high-need/low-scoring districts is visible rather than asserted.
    Never substitutes 0 for a missing/suppressed value -- rows with no
    weighted_math_rate (because nothing was observed) are counted and
    reported as such, not averaged in as zero."""
    rows = fetch_all(conn, """
        SELECT v.district_code, v.school_year, v.district_type, v.type_verified,
               v.is_verified_regular_operating, v.observed_grade_share,
               v.total_valid_scores, v.weighted_math_rate, v.complete_grade_district,
               dem.low_income_pct, e.total_enrollment
        FROM v_cohort_eligibility v
        LEFT JOIN district_demographic dem
            ON dem.district_code = v.district_code AND dem.school_year = v.school_year
        LEFT JOIN enrollment e
            ON e.district_code = v.district_code AND e.school_year = v.school_year
    """)
    cols = ["district_code", "school_year", "district_type", "type_verified",
            "is_verified_regular_operating", "observed_grade_share", "total_valid_scores",
            "weighted_math_rate", "complete_grade_district", "low_income_pct", "total_enrollment"]

    def reason(d: dict) -> str:
        if not d["is_verified_regular_operating"]:
            return "not_verified_regular_operating"
        share_ok = d["observed_grade_share"] is not None and d["observed_grade_share"] >= final_share
        scores_ok = d["total_valid_scores"] is not None and d["total_valid_scores"] >= final_min_scores
        if not share_ok:
            return "insufficient_grade_coverage"
        if not scores_ok:
            return "insufficient_valid_scores"
        return "included"

    def summarize(group: list[dict]) -> dict:
        n = len(group)
        inc = [g for g in group if g["low_income_pct"] is not None]
        enr = [g for g in group if g["total_enrollment"] is not None]
        rate = [g for g in group if g["weighted_math_rate"] is not None]
        cov = [g for g in group if g["observed_grade_share"] is not None]
        return {
            "n": n,
            "n_with_observed_outcome": len(rate),
            "mean_low_income_pct": round(sum(g["low_income_pct"] for g in inc) / len(inc), 3) if inc else None,
            "mean_enrollment": round(sum(g["total_enrollment"] for g in enr) / len(enr), 1) if enr else None,
            "mean_weighted_math_rate": round(sum(g["weighted_math_rate"] for g in rate) / len(rate), 3) if rate else None,
            "mean_observed_grade_share": round(sum(g["observed_grade_share"] for g in cov) / len(cov), 3) if cov else None,
        }

    by_year = {}
    for r in rows:
        d = dict(zip(cols, r))
        d["_reason"] = reason(d)
        y = d["school_year"]
        by_year.setdefault(y, []).append(d)

    report = {}
    for y, group in sorted(by_year.items()):
        by_reason = {}
        for reason_label in ("included", "not_verified_regular_operating",
                              "insufficient_grade_coverage", "insufficient_valid_scores"):
            subset = [g for g in group if g["_reason"] == reason_label]
            by_reason[reason_label] = summarize(subset)

        inclusive = [g for g in group if g["_reason"] == "included"]
        complete_grade_included = [g for g in inclusive if g["complete_grade_district"]]
        excluded_from_inclusive = [g for g in group if g["_reason"] != "included"]

        report[str(y)] = {
            "by_exclusion_reason": by_reason,
            "inclusive_cohort": summarize(inclusive),
            "complete_grade_subset_of_inclusive": summarize(complete_grade_included),
            "excluded_from_inclusive_total": summarize(excluded_from_inclusive),
        }
    return report


def main() -> int:
    conn = connect()
    try:
        sensitivity = assess_thresholds(conn)
        OUT_SENSITIVITY.parent.mkdir(parents=True, exist_ok=True)
        OUT_SENSITIVITY.write_text(json.dumps(sensitivity, indent=2, default=str), encoding="utf-8")

        # Candidate rule under test: >=50% observed-grade share, >=100 valid scores.
        # Print the grid around it so the final choice in docs/decisions.md is
        # traceable to this exact output, not asserted from memory.
        print("Threshold sensitivity on development years 2019/2022/2023 "
              "(verified regular-operating districts only):")
        print(f"{'share>=':>8} {'scores>=':>9} {'n':>5} {'mean_low_income':>16} {'mean_rate':>10}")
        for row in sensitivity["grid"]:
            print(f"{row['observed_grade_share_min']:>8} {row['min_valid_scores']:>9} "
                  f"{row['n']:>5} {str(row['mean_low_income_pct']):>16} {str(row['mean_weighted_math_rate']):>10}")

        final_share, final_min_scores = 0.50, 100
        dataset = build_analysis_dataset(conn, final_share, final_min_scores)
        write_csv(dataset, OUT_DATASET)

        by_year = {}
        for r in dataset:
            y = r["school_year"]
            by_year.setdefault(y, {"total": 0, "eligible": 0})
            by_year[y]["total"] += 1
            by_year[y]["eligible"] += int(r["inclusive_eligible"])
        print("\nApplied rule (share>=0.50, scores>=100) row counts by year:")
        for y in sorted(by_year):
            print(f"  {y}: total={by_year[y]['total']} eligible={by_year[y]['eligible']}")

        print(f"\nSensitivity grid written to {OUT_SENSITIVITY.relative_to(ROOT)}")
        print(f"Analysis dataset written to {OUT_DATASET.relative_to(ROOT)}")

        audit = exclusion_audit(conn, final_share, final_min_scores)
        OUT_EXCLUSION.parent.mkdir(parents=True, exist_ok=True)
        OUT_EXCLUSION.write_text(json.dumps(audit, indent=2, default=str), encoding="utf-8")
        print(f"\nExclusion audit (inclusive vs. complete-grade cohort, by year) written to "
              f"{OUT_EXCLUSION.relative_to(ROOT)}")
        for y, rep in audit.items():
            inc = rep["inclusive_cohort"]
            cg = rep["complete_grade_subset_of_inclusive"]
            print(f"  {y}: inclusive n={inc['n']} mean_low_income={inc['mean_low_income_pct']} "
                  f"mean_rate={inc['mean_weighted_math_rate']}  |  complete-grade n={cg['n']} "
                  f"mean_low_income={cg['mean_low_income_pct']} mean_rate={cg['mean_weighted_math_rate']}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
