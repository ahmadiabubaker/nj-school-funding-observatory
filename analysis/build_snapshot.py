"""Build the small, read-only district directory used by the local demo."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from scripts.loaders.common import key

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/raw/enrollment/2024-25/files/enrollment_2425.xlsx"
TARGET = ROOT / "output/modeling/district_directory.csv"


def main() -> None:
    if not SOURCE.exists():
        raise FileNotFoundError(f"Required NJDOE enrollment workbook is missing: {SOURCE}")
    workbook = load_workbook(SOURCE, read_only=True, data_only=True)
    try:
        sheet = workbook["District"]
        rows = []
        for row in sheet.iter_rows(min_row=4, values_only=True):
            if len(row) < 4:
                continue
            code = key(row[0], row[2])
            if code is not None:
                rows.append({"district_code": code, "county_name": str(row[1] or ""),
                             "district_name": str(row[3] or "")})
    finally:
        workbook.close()
    frame = pd.DataFrame(rows).drop_duplicates("district_code")
    if frame.empty or frame.district_code.duplicated().any():
        raise ValueError("District directory is empty or has duplicate codes")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    frame.sort_values("district_code").to_csv(TARGET, index=False)
    print(f"Wrote {len(frame)} district names to {TARGET}")


if __name__ == "__main__":
    main()
