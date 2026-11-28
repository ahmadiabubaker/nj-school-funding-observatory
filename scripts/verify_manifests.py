"""Verify every recorded source and extracted file against its SHA-256 digest."""

import csv
import hashlib
from pathlib import Path


root = Path(__file__).resolve().parents[1]
checked = 0
problems = []
for manifest, field in (("manifest.csv", "path"),
                        ("extracted_manifest.csv", "extracted_path")):
    with (root / "data" / manifest).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            checked += 1
            path = root / row[field]
            if not path.is_file():
                problems.append((row[field], "missing"))
                continue
            with path.open("rb") as content:
                digest = hashlib.file_digest(content, "sha256").hexdigest()
            if digest != row["sha256"]:
                problems.append((row[field], "SHA-256 mismatch"))
print(f"Checked {checked} manifest records; {len(problems)} problems")
for problem in problems[:20]:
    print(*problem)
if problems:
    raise SystemExit(1)
