"""Check category-cell scale and sum-to-total reconciliation in NJDOE aid details."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from audit_coverage import ROOT, RAW, OUT, YEARS, county_map, key, norm, num


def main():
    counties = county_map()
    results = {}
    for year in YEARS:
        path = next(p for p in (RAW / "state_aid" / year / "files").glob("*.xlsx")
                    if "district" in p.name.lower())
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        if year == "2015-16":
            h, ci, di, start, stop, total_index = 7, 0, 2, 4, 16, 16
        elif year == "2016-17":
            h, ci, di, start, stop, total_index = 7, 0, 2, 4, 18, 18
        elif year == "2017-18":
            h, ci, di, start, stop, total_index = 4, 0, 1, 7, 20, 20
        elif year == "2018-19":
            h, ci, di, start, stop, total_index = 5, 0, 1, 6, 13, 13
        elif year in ("2019-20", "2020-21"):
            h, ci, di, start, stop, total_index = 5, 0, 1, 6, 14, 14
        else:
            h, ci, di, start, stop, total_index = 5, 0, 1, 4, 13, 13
        counts = Counter()
        mismatches = []
        examples = []
        for row in ws.iter_rows(min_row=h + 1, values_only=True):
            county = counties.get(norm(row[ci])) if ci < len(row) else None
            district = key(county, row[di]) if county is not None else None
            if district is None:
                continue
            total = num(row[total_index]) if total_index < len(row) else None
            if total is None:
                continue
            category_values = [num(row[i]) for i in range(start, stop)]
            counts["districts"] += 1
            counts["category_slots"] += len(category_values)
            counts["numeric_cells"] += sum(v is not None for v in category_values)
            counts["nonzero_cells"] += sum(v is not None and v != 0 for v in category_values)
            category_sum = sum(v or 0 for v in category_values)
            if abs(category_sum - total) > 1:
                mismatches.append({"district": district, "total": total,
                                   "category_sum": category_sum, "difference": category_sum-total})
            if len(examples) < 2:
                examples.append({"district": district, "total": total,
                                 "category_sum": category_sum})
        wb.close()
        results[year] = {"path": str(path.relative_to(ROOT)), **counts,
                         "mismatch_count": len(mismatches),
                         "mismatch_examples": mismatches[:8], "examples": examples}
        print(year, results[year])
    results["total"] = {
        name: sum(r[name] for r in results.values())
        for name in ("districts", "category_slots", "numeric_cells", "nonzero_cells", "mismatch_count")
    }
    (OUT / "aid_category_summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("TOTAL", results["total"])


if __name__ == "__main__":
    main()
