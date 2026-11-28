"""Audit NJDOE district performance workbooks for the proposed ML dataset."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from xlsx_stream import Workbook


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "audit"
YEARS = ["2018-19", "2021-22", "2022-23", "2023-24", "2024-25"]


def normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def header_and_map(book: Workbook, sheet: str) -> tuple[int, dict[str, int]]:
    for row_number, row in book.iter_rows(sheet, max_rows=10):
        keys = {normalized(v): k for k, v in row.items()}
        if "countycode" in keys and "districtcode" in keys:
            return row_number, keys
    raise ValueError(f"No district header: {book.path.name} / {sheet}")


def text(row: dict[int, str], header: dict[str, int], *names: str) -> str:
    for name in names:
        key = normalized(name)
        if key in header:
            return row.get(header[key], "").strip()
    return ""


def number(value: str) -> float | None:
    value = value.strip().replace(",", "").rstrip("%")
    try:
        result = float(value)
        return result if result == result else None
    except ValueError:
        return None


def district_key(row: dict[int, str], header: dict[str, int]) -> str:
    return text(row, header, "CountyCode", "COUNTY_CODE").zfill(2) + "-" + text(
        row, header, "DistrictCode", "DISTRICT_CODE").zfill(4)


def scan_header(book: Workbook, sheet: str) -> dict:
    header_row, header = header_and_map(book, sheet)
    districts: set[str] = set()
    names = {}
    rows = 0
    invalid_codes = 0
    for row_number, row in book.iter_rows(sheet):
        if row_number <= header_row:
            continue
        county = text(row, header, "CountyCode", "COUNTY_CODE")
        district = text(row, header, "DistrictCode", "DISTRICT_CODE")
        if not county and not district:
            continue
        rows += 1
        key = district_key(row, header)
        if not (len(county) == 2 and county.isdigit() and len(district) == 4 and district.isdigit()):
            invalid_codes += 1
        districts.add(key)
        names[key] = text(row, header, "DistrictName", "DISTRICT_NAME")
    return dict(sheet=sheet, header_row=header_row, rows=rows,
                distinct_districts=len(districts), invalid_code_rows=invalid_codes,
                district_keys=sorted(districts), names=names)


def scan_demographics(book: Workbook, sheet: str, year: str) -> dict:
    header_row, header = header_and_map(book, sheet)
    fields = {
        "low_income": ["Economically Disadvantaged Students"],
        "disability": ["Students with Disabilities"],
        "english_learner": ["English Learners", "Multilingual Learners"],
    }
    stats = {name: Counter() for name in fields}
    districts = set()
    duplicate_keys = 0
    rows = 0
    example_values = {name: set() for name in fields}
    complete_numeric_keys = set()
    for row_number, row in book.iter_rows(sheet):
        if row_number <= header_row:
            continue
        if "schoolyear" in header and text(row, header, "SchoolYear") != year:
            continue
        county = text(row, header, "CountyCode")
        district = text(row, header, "DistrictCode")
        if not county or not district:
            continue
        rows += 1
        key = district_key(row, header)
        if key in districts:
            duplicate_keys += 1
        districts.add(key)
        complete = True
        for name, alternatives in fields.items():
            raw = text(row, header, *alternatives)
            parsed = number(raw)
            stats[name]["numeric" if parsed is not None else ("blank" if not raw else "suppressed_or_text")] += 1
            if parsed is None and raw:
                example_values[name].add(raw)
            if parsed is None:
                complete = False
        if complete:
            complete_numeric_keys.add(key)
    return dict(sheet=sheet, header_row=header_row, rows=rows,
                distinct_districts=len(districts), duplicate_keys=duplicate_keys,
                complete_numeric_keys=sorted(complete_numeric_keys),
                fields={name: dict(counts=stats[name],
                                   nonnumeric_examples=sorted(example_values[name])[:8],
                                   source_column=next((alt for alt in alternatives if normalized(alt) in header), None))
                        for name, alternatives in fields.items()})


def scan_math(book: Workbook, sheet: str, year: str) -> dict:
    header_row, header = header_and_map(book, sheet)
    groups = Counter()
    grade_labels = Counter()
    current_rows = 0
    target_rows = 0
    target_by_district: dict[str, list[tuple[int, float | None, float | None, str, str]]] = defaultdict(list)
    duplicate_district_grades = 0
    seen_district_grades = set()
    suppression = Counter()
    key_examples = []
    for row_number, row in book.iter_rows(sheet):
        if row_number <= header_row:
            continue
        if "schoolyear" in header and text(row, header, "SchoolYear") != year:
            continue
        county = text(row, header, "CountyCode")
        district = text(row, header, "DistrictCode")
        if not county or not district:
            continue
        current_rows += 1
        group = text(row, header, "Student Group", "StudentGroup")
        groups[group] += 1
        if group not in {"Districtwide", "All Students"}:
            continue
        grade_raw = text(row, header, "Grade", "Grade/Subject", "GradeTest")
        grade_labels[grade_raw] += 1
        match = re.fullmatch(r"Grade\s*0?([3-8])", grade_raw, flags=re.I)
        if not match:
            continue
        grade = int(match.group(1))
        key = district_key(row, header)
        if (key, grade) in seen_district_grades:
            duplicate_district_grades += 1
        seen_district_grades.add((key, grade))
        tested_raw = text(row, header, "ValidScores", "Valid Scores", "ValidScores_District")
        prof_raw = text(row, header, "MetExceed", "% testers met or exceeded expectations",
                        "ProficiencyRate_District")
        tested = number(tested_raw)
        proficient = number(prof_raw)
        if tested is None:
            suppression[f"tested:{tested_raw or '<blank>'}"] += 1
        if proficient is None:
            suppression[f"proficiency:{prof_raw or '<blank>'}"] += 1
        target_by_district[key].append((grade, tested, proficient, tested_raw, prof_raw))
        target_rows += 1
        if len(key_examples) < 3 and tested is not None and proficient is not None:
            key_examples.append(dict(district=key, grade=grade,
                                     tested=tested, proficiency=proficient))

    fully_observed = 0
    partially_observed = 0
    no_numeric = 0
    weighted = {}
    fully_observed_keys = []
    grade_count = Counter()
    for key, records in target_by_district.items():
        grade_count[len(records)] += 1
        valid = [(n, pct) for _, n, pct, _, _ in records if n is not None and pct is not None and n > 0]
        if len(valid) == len(records):
            fully_observed += 1
            fully_observed_keys.append(key)
        elif valid:
            partially_observed += 1
        else:
            no_numeric += 1
        if valid:
            weighted[key] = round(sum(n * pct for n, pct in valid) / sum(n for n, _ in valid), 3)
    return dict(sheet=sheet, header_row=header_row, current_year_rows=current_rows,
                groups=groups.most_common(12), grade_labels=grade_labels.most_common(),
                grade_3_8_all_student_rows=target_rows,
                districts_with_grade_3_8_rows=len(target_by_district),
                fully_observed_districts=fully_observed,
                partially_observed_districts=partially_observed,
                no_numeric_districts=no_numeric,
                district_grade_count_distribution=dict(sorted(grade_count.items())),
                duplicate_district_grades=duplicate_district_grades,
                suppression=suppression.most_common(12), examples=key_examples,
                weighted_districts=weighted,
                fully_observed_keys=sorted(fully_observed_keys))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    summaries = {}
    for year in YEARS:
        path = ROOT / "data" / "raw" / "spr" / year / f"spr_{year}_district_state_detail.xlsx"
        with Workbook(path) as book:
            header_sheet = "HeaderContact" if "HeaderContact" in book.sheets else "Header and Contact"
            math_sheet = "MathPerformancebyTest" if "MathPerformancebyTest" in book.sheets else "MathPerformanceByGradeTest"
            summaries[year] = dict(
                file=path.relative_to(ROOT).as_posix(),
                sheets=len(book.sheets),
                header=scan_header(book, header_sheet),
                demographics=scan_demographics(book, "EnrollmentTrendsByStudentGroup", year),
                math=scan_math(book, math_sheet, year),
            )
        print(year, "districts", summaries[year]["header"]["distinct_districts"],
              "demographics", summaries[year]["demographics"]["distinct_districts"],
              "grade 3-8 districts", summaries[year]["math"]["districts_with_grade_3_8_rows"],
              "fully observed", summaries[year]["math"]["fully_observed_districts"])
    output = OUT / "spr_summary.json"
    output.write_text(json.dumps(summaries, indent=2, ensure_ascii=False), encoding="utf-8")
    print("wrote", output.relative_to(ROOT))


if __name__ == "__main__":
    main()
