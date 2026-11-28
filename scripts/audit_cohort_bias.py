"""Measure how requiring every reported math grade changes the district cohort.

This is a descriptive audit of published cells, not model fitting or test scoring.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from audit_spr import YEARS, district_key, header_and_map, number, text
from xlsx_stream import Workbook


ROOT = Path(__file__).resolve().parents[1]


def mean(values):
    return round(statistics.mean(values), 3) if values else None


def median(values):
    return round(statistics.median(values), 3) if values else None


def audit_year(year: str) -> dict:
    path = ROOT / "data" / "raw" / "spr" / year / f"spr_{year}_district_state_detail.xlsx"
    with Workbook(path) as book:
        demographics = {}
        sheet = "EnrollmentTrendsByStudentGroup"
        header_row, header = header_and_map(book, sheet)
        for row_no, row in book.iter_rows(sheet):
            if row_no <= header_row:
                continue
            if "schoolyear" in header and text(row, header, "SchoolYear") != year:
                continue
            if not text(row, header, "CountyCode") or not text(row, header, "DistrictCode"):
                continue
            demographics[district_key(row, header)] = number(
                text(row, header, "Economically Disadvantaged Students")
            )

        sheet = "MathPerformancebyTest" if "MathPerformancebyTest" in book.sheets else "MathPerformanceByGradeTest"
        header_row, header = header_and_map(book, sheet)
        records = defaultdict(list)
        grade_weighted = defaultdict(lambda: [0.0, 0.0])
        rate_precision = Counter()
        missing_rate_tokens = Counter()
        for row_no, row in book.iter_rows(sheet):
            if row_no <= header_row:
                continue
            if "schoolyear" in header and text(row, header, "SchoolYear") != year:
                continue
            if text(row, header, "Student Group", "StudentGroup") not in {"Districtwide", "All Students"}:
                continue
            label = text(row, header, "Grade", "Grade/Subject", "GradeTest").lower().replace(" ", "")
            if label not in {f"grade{grade:02d}" for grade in range(3, 9)} | {f"grade{grade}" for grade in range(3, 9)}:
                continue
            if not text(row, header, "CountyCode") or not text(row, header, "DistrictCode"):
                continue
            grade = int(label[-1])
            valid_raw = text(row, header, "ValidScores", "Valid Scores", "ValidScores_District")
            rate_raw = text(row, header, "MetExceed", "% testers met or exceeded expectations", "ProficiencyRate_District")
            valid, rate = number(valid_raw), number(rate_raw)
            if rate is not None:
                rate_precision["whole_number" if rate.is_integer() else "fractional"] += 1
            else:
                missing_rate_tokens[rate_raw or "<blank>"] += 1
            observed = valid is not None and valid > 0 and rate is not None
            records[district_key(row, header)].append((grade, valid, rate, valid_raw, rate_raw, observed))
            if observed:
                grade_weighted[grade][0] += valid * rate
                grade_weighted[grade][1] += valid

    cohorts = {"strict": [], "dropped_by_strict": []}
    reasons = Counter()
    threshold = {"inclusive_candidate": 0, "strict_candidate": 0}
    for key, rows in records.items():
        observed = [r for r in rows if r[5]]
        if not observed:
            continue
        valid_total = sum(r[1] for r in observed)
        weighted_rate = sum(r[1] * r[2] for r in observed) / valid_total
        strict = len(observed) == len(rows)
        cohorts["strict" if strict else "dropped_by_strict"].append(
            (key, weighted_rate, valid_total, demographics.get(key), len(rows), len(observed))
        )
        if len(observed) / len(rows) >= 0.5 and valid_total >= 100:
            threshold["inclusive_candidate"] += 1
            if strict:
                threshold["strict_candidate"] += 1
        if not strict:
            missing = [r for r in rows if not r[5]]
            if any("<10%" in r[4] for r in missing):
                reasons["has_below_10_percent"] += 1
            if any("fewer than 10 testers" in r[4].lower() or "fewer than 10 testers" in r[3].lower() for r in missing):
                reasons["has_fewer_than_10_testers"] += 1
            if any("*" in r[4] for r in missing):
                reasons["has_star"] += 1

    return {
        "year": year,
        "districts_with_observed_grade": sum(map(len, cohorts.values())),
        "cohorts": {
            name: {
                "n": len(rows),
                "mean_rate": mean([r[1] for r in rows]),
                "median_rate": median([r[1] for r in rows]),
                "median_valid_scores": median([r[2] for r in rows]),
                "mean_low_income": mean([r[3] for r in rows if r[3] is not None]),
                "median_low_income": median([r[3] for r in rows if r[3] is not None]),
                "low_income_numeric_n": sum(r[3] is not None for r in rows),
            }
            for name, rows in cohorts.items()
        },
        "dropped_reason_counts_overlapping": dict(reasons),
        "published_rate_precision_counts": dict(rate_precision),
        "missing_rate_tokens": dict(missing_rate_tokens),
        "unjoined_candidate_counts_before_predictors_or_district_type": threshold,
        "grade_statewide_observed": {
            str(grade): {"weighted_rate": round(v[0] / v[1], 3), "valid_scores": int(v[1])}
            for grade, v in sorted(grade_weighted.items()) if v[1]
        },
    }


def main() -> None:
    result = {year: audit_year(year) for year in YEARS}
    output = ROOT / "data" / "audit" / "cohort_bias.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for year, row in result.items():
        print(year, row["cohorts"], row["dropped_reason_counts_overlapping"])
    print(output)


if __name__ == "__main__":
    main()
