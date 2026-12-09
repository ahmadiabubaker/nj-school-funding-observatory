"""Single command to regenerate this analysis phase end to end, against an
already-loaded database (run scripts/run_full_load.py first if starting from
empty -- this script does not touch ingestion).

Order matters: district type verification must run before cohort/features/
eda, since those read district.district_type/type_verified.

    .venv/Scripts/python.exe analysis/run_analysis.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = sys.executable

STEPS = [
    ["db/apply_migrations.py"],
    ["scripts/loaders/classify_district_types_draft.py"],
    ["analysis/district_types.py"],
    ["analysis/cohort.py"],
    ["analysis/features.py"],
    ["analysis/eda.py"],
    ["-m", "analysis.funding_results"],
]


def main() -> int:
    for step in STEPS:
        print(f"\n=== {' '.join(step)} ===")
        result = subprocess.run([PYTHON, *step], cwd=ROOT)
        if result.returncode != 0:
            print(f"FAILED: {' '.join(step)}", file=sys.stderr)
            return result.returncode
    print("\nAnalysis phase complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
