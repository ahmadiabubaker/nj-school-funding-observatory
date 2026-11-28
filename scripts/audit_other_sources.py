"""Inventory enrollment, aid, and spending worksheet layouts without changing raw files."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "audit"


def short(value: object) -> str:
    return " ".join(str(value or "").split())[:90]


def workbook(path: Path, all_sheets: bool = False) -> dict:
    wb = load_workbook(path, read_only=True, data_only=True)
    result = {"path": str(path.relative_to(ROOT)), "sheets": []}
    for name in wb.sheetnames if all_sheets else wb.sheetnames[:5]:
        ws = wb[name]
        rows = []
        for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row or 0, 8), values_only=True):
            cells = [short(v) for v in row[:30]]
            if any(cells):
                rows.append(cells)
        result["sheets"].append({"name": name, "rows": ws.max_row,
                                 "columns": ws.max_column, "first_rows": rows[:8]})
    wb.close()
    return result


def main() -> None:
    records = []
    for source in ("enrollment", "state_aid"):
        for folder in sorted((RAW / source).iterdir()):
            candidates = list((folder / "files").glob("*.xlsx"))
            if source == "state_aid":
                candidates = [p for p in candidates if "district" in p.name.lower()]
            for path in candidates:
                records.append({"source": source, "year": folder.name,
                                **workbook(path, all_sheets=source == "enrollment")})
    for path in sorted((RAW / "tges").rglob("*.xlsx")):
        records.append({"source": "tges", "year": path.parent.name, **workbook(path)})
    for path in sorted((RAW / "tges").rglob("CSG1.CSV")):
        with path.open(encoding="latin-1", newline="") as stream:
            reader = csv.reader(stream)
            rows = [next(reader) for _ in range(5)]
        records.append({"source": "tges_csv", "year": path.parent.parent.name,
                        "path": str(path.relative_to(ROOT)), "first_rows": rows})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "other_source_schemas.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    for r in records:
        print(r["source"], r["year"], Path(r["path"]).name,
              [(s["name"], s["rows"], s["columns"]) for s in r.get("sheets", [])])


if __name__ == "__main__":
    main()
