"""Print duplicate-looking source records found during the coverage audit."""

import csv
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from audit_coverage import RAW, county_map, key, norm


counties = county_map()
enrollment_path = RAW / "enrollment/2018-19/files/EnrollmentReport.xlsx"
wb = load_workbook(enrollment_path, read_only=True, data_only=True)
ws = wb[wb.sheetnames[0]]
records = defaultdict(list)
for n, row in enumerate(ws.iter_rows(min_row=4, values_only=True), 4):
    k = key(row[0], row[2])
    if k:
        records[(k, row[4], row[6], row[7])].append((n, row[5], row[22]))
print("enrollment 2018-19 duplicate groups")
for k, rows in records.items():
    if len(rows) > 1:
        print(k, rows)
wb.close()

for path in [RAW / "tges/2020/files/DETAIL_FY18_OCT_accessible_et.xlsx",
             RAW / "tges/2025/tges_2023-24_audited_detail.xlsx"]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = defaultdict(list)
    for n, row in enumerate(ws.iter_rows(min_row=4, max_row=700, values_only=True), 4):
        county = counties.get(norm(row[0]))
        k = key(county, row[2]) if county is not None else None
        if k:
            rows[k].append((n, row[1], row[9:12]))
    print("\n", path.name, "duplicate groups")
    for k, values in rows.items():
        if len(values) > 1:
            print(k, values)
    wb.close()
