"""Measure cross-source district coverage for the proposed school-year analysis."""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "audit"
YEARS = [f"{year}-{str(year + 1)[-2:]}" for year in range(2015, 2025)]


def key(county: object, district: object) -> str | None:
    try:
        co, dist = int(county), int(district)
    except (TypeError, ValueError):
        return None
    if not (1 <= co <= 41 and 1 <= dist <= 9999):
        return None
    return f"{co:02d}-{dist:04d}"


def num(value: object) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip().replace(",", "").replace("$", ""))
    except (TypeError, ValueError):
        return None


def norm(value: object) -> str:
    return re.sub("[^a-z0-9]", "", str(value or "").lower())


def find_header(rows, required: tuple[str, ...], maxrow: int = 12):
    for n, row in enumerate(rows, start=1):
        names = {norm(v): i for i, v in enumerate(row) if norm(v)}
        if len(names) >= 4 and all(any(w in name for name in names) for w in required):
            return n, names
        if n >= maxrow:
            break
    raise ValueError(f"Missing header with {required}")


def col(names, *patterns):
    for pattern in patterns:
        for name, index in names.items():
            if pattern == name:
                return index
    for pattern in patterns:
        for name, index in names.items():
            if pattern in name:
                return index
    return None


def cell(row, index):
    return row[index] if index is not None and index < len(row) else None


def county_map():
    path = RAW / "enrollment/2024-25/files/enrollment_2425.xlsx"
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["District"]
    mapping = {norm(row[1]): int(row[0]) for row in ws.iter_rows(min_row=4, values_only=True)
               if row[0] and row[1] and str(row[0]).strip().isdigit()}
    wb.close()
    return mapping


def enrollment(year):
    path = next((RAW / "enrollment" / year / "files").glob("*.xlsx"))
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["District"] if "District" in wb else wb[wb.sheetnames[0]]
    first = list(ws.iter_rows(max_row=4, values_only=True))
    header_row, names = find_header(first, ("county", "dist"))
    keys, totals, duplicates = set(), {}, 0
    grades = Counter()
    if "District" in wb:
        ci, di = col(names, "countycode"), col(names, "districtcode")
        ni = col(names, "totalenrollment")
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            k = key(cell(row, ci), cell(row, di))
            if not k:
                continue
            if k in keys:
                duplicates += 1
            keys.add(k)
            totals[k] = num(cell(row, ni))
        method = "district worksheet"
    else:
        ci, di = col(names, "countyid"), col(names, "distid")
        gi, ni = col(names, "gradelevel"), col(names, "rowtotal")
        school_name = col(names, "schoolname")
        program = col(names, "prgcode")
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            k = key(cell(row, ci), cell(row, di))
            if not k:
                continue
            grade = str(cell(row, gi) or "").strip().upper()
            grades[grade] += 1
            # The source includes school and grade detail plus district/county
            # subtotals. The one District Total / Total row is the right grain.
            if (str(cell(row, school_name)).strip().lower() != "district total"
                    or grade != "TOTAL" or str(cell(row, program)).strip() != "55"):
                continue
            val = num(cell(row, ni))
            if k in keys:
                duplicates += 1
                if totals[k] != val:
                    raise ValueError(f"Conflicting enrollment duplicate: {year} {k}")
            totals[k] = val
            keys.add(k)
        method = "District Total / Total row, deduplicated"
    wb.close()
    return {"year": year, "path": str(path.relative_to(ROOT)), "method": method,
            "districts": len(keys), "with_numeric_total": sum(v is not None for v in totals.values()),
            "duplicate_source_keys": duplicates, "grade_labels": grades.most_common(20),
            "totals": totals}


def aid(year, counties):
    folder = RAW / "state_aid" / year / "files"
    path = next(p for p in folder.glob("*.xlsx") if "district" in p.name.lower())
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    if year == "2015-16":
        h, names = 7, {"county": 0, "dist": 2, "fy1617k12aid": 16}
    elif year == "2016-17":
        h, names = 7, {"county": 0, "dist": 2, "fy1617k12aid": 18}
    else:
        try:
            h, names = find_header(ws.iter_rows(max_row=12, values_only=True), ("county", "dist"))
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
    ci, di = col(names, "county"), col(names, "dist")
    # FY total is the last K-12 aid total column before difference/percent columns.
    total_candidates = [(name, i) for name, i in names.items() if
                        ("total" in name or "k12aid" in name) and
                        "difference" not in name and "percent" not in name and "fy" in name]
    if not total_candidates:
        total_candidates = [(name, i) for name, i in names.items() if
                            "k12aid" in name and "difference" not in name]
    totals = {}
    duplicate = 0
    unrecognized_counties = Counter()
    for row in ws.iter_rows(min_row=h + 1, values_only=True):
        county_name = norm(cell(row, ci))
        county = counties.get(county_name)
        if county is None:
            if cell(row, ci):
                unrecognized_counties[str(cell(row, ci))] += 1
            continue
        k = key(county, cell(row, di))
        if not k:
            continue
        if k in totals:
            duplicate += 1
        vals = [num(cell(row, i)) for _, i in total_candidates]
        totals[k] = next((v for v in reversed(vals) if v is not None), None)
    wb.close()
    return {"year": year, "path": str(path.relative_to(ROOT)),
            "districts": len(totals), "numeric_total": sum(v is not None for v in totals.values()),
            "duplicate_keys": duplicate, "unrecognized_counties": unrecognized_counties,
            "total_columns": total_candidates, "totals": totals}


def spending(year, counties):
    paths = list((RAW / "tges").rglob("DETAIL_FY*.xlsx")) + list((RAW / "tges").rglob("DETAIL_FY*.CSV")) + list((RAW / "tges").rglob("tges_*_audited_detail.xlsx"))
    fiscal = int(year[:4]) + 1
    selected = [p for p in paths if (f"FY{fiscal % 100:02d}" in p.name.upper() or
                                   f"{year}_audited" in p.name)]
    if len(selected) != 1:
        raise ValueError((year, [p.name for p in selected]))
    path = selected[0]
    if path.suffix.lower() == ".csv":
        stream = path.open(encoding="latin-1", newline="")
        rows = csv.reader(stream)
        h, names = find_header(rows, ("coname", "dist"))
        stream.close()
        stream = path.open(encoding="latin-1", newline="")
        rows = csv.reader(stream)
        for _ in range(h):
            next(rows)
    else:
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        h, names = find_header(ws.iter_rows(max_row=5, values_only=True), ("county", "dist"))
        rows = ws.iter_rows(min_row=h + 1, values_only=True)
    ci = col(names, "county", "coname")
    di = col(names, "dist", "districtcode")
    pi = col(names, "calculatedperpupilamount", "pp20", "pp21")
    total_i = col(names, "totalspending", "exp20", "exp21")
    totals, pp = {}, {}
    duplicate = 0
    unrecognized_counties = Counter()
    for row in rows:
        county_name = norm(cell(row, ci))
        county = counties.get(county_name)
        if county is None:
            if cell(row, ci):
                unrecognized_counties[str(cell(row, ci))] += 1
            continue
        k = key(county, cell(row, di))
        if not k:
            continue
        if k in pp:
            duplicate += 1
            if pp[k] != num(cell(row, pi)) or totals[k] != num(cell(row, total_i)):
                raise ValueError(f"Conflicting spending duplicate: {year} {k}")
        pp[k] = num(cell(row, pi))
        totals[k] = num(cell(row, total_i))
    if path.suffix.lower() == ".csv":
        stream.close()
    else:
        wb.close()
    return {"year": year, "path": str(path.relative_to(ROOT)),
            "districts": len(pp), "numeric_per_pupil": sum(v is not None for v in pp.values()),
            "duplicate_keys": duplicate, "unrecognized_counties": unrecognized_counties,
            "per_pupil_column": next((name for name, i in names.items() if i == pi), None),
            "per_pupil": pp, "totals": totals}


def main():
    counties = county_map()
    spr = json.loads((OUT / "spr_summary.json").read_text(encoding="utf-8"))
    results = {"county_map": counties, "enrollment": {}, "aid": {}, "spending": {}, "model_coverage": {}}
    for year in YEARS:
        results["enrollment"][year] = enrollment(year)
        results["aid"][year] = aid(year, counties)
        if year != "2024-25":
            results["spending"][year] = spending(year, counties)
    for outcome_year in spr:
        prior_start = int(outcome_year[:4]) - 1
        prior_year = f"{prior_start}-{str(prior_start + 1)[-2:]}"
        outcomes = set(spr[outcome_year]["math"]["weighted_districts"])
        full_outcomes = set(spr[outcome_year]["math"]["fully_observed_keys"])
        demographics = set(spr[outcome_year]["demographics"]["complete_numeric_keys"])
        enr = {k for k, v in results["enrollment"][outcome_year]["totals"].items() if v is not None and v > 0}
        aid_keys = {k for k, v in results["aid"][prior_year]["totals"].items() if v is not None}
        spend = {k for k, v in results["spending"][prior_year]["per_pupil"].items() if v is not None}
        joined = outcomes & demographics & enr & aid_keys & spend
        full_joined = full_outcomes & joined
        results["model_coverage"][outcome_year] = {
            "outcome_numeric_districts": len(outcomes), "outcome_and_enrollment": len(outcomes & enr),
            "outcome_and_prior_aid": len(outcomes & aid_keys),
            "outcome_and_prior_spending": len(outcomes & spend),
            "outcome_and_all_predictors": len(joined),
            "full_reported_grades_and_all_predictors": len(full_joined),
            "eligible_keys": sorted(joined), "full_eligible_keys": sorted(full_joined),
            "outcome_charter_keys": sum(k.startswith("80-") for k in outcomes),
            "prior_year": prior_year,
            "missing_enrollment_examples": sorted(outcomes - enr)[:10],
            "missing_aid_examples": sorted(outcomes - aid_keys)[:10],
            "missing_spending_examples": sorted(outcomes - spend)[:10],
        }
    (OUT / "coverage_summary.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    for section in ("enrollment", "aid", "spending"):
        print("\n", section)
        for year, record in results[section].items():
            print(year, record["districts"], record.get("numeric_total", record.get("numeric_per_pupil", record.get("with_numeric_total"))),
                  "dups", record.get("duplicate_keys", record.get("duplicate_source_keys")),
                  "unknown counties", record.get("unrecognized_counties", {}))
    print("\nmodel coverage")
    for year, record in results["model_coverage"].items():
        print(year, {k: v for k, v in record.items() if not k.endswith("_keys") and not k.endswith("_examples")})
    common = set.intersection(*(set(v["full_eligible_keys"]) for v in results["model_coverage"].values()))
    print("full eligible in all 5 outcome years", len(common))


if __name__ == "__main__":
    main()
