"""Run the full Nov 27-30 vertical slice: migrations, four loaders, validation.

    .venv/Scripts/python.exe scripts/run_recent_slice.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"

STEPS = [
    ["db/apply_migrations.py"],
    ["scripts/loaders/load_enrollment_2025.py"],
    ["scripts/loaders/load_aid_fy2025.py"],
    ["scripts/loaders/load_spending_fy2024.py"],
    ["scripts/loaders/load_spr_2025.py"],
    ["scripts/validation/validate_recent_slice.py"],
]


def main() -> int:
    for step in STEPS:
        print(f"\n=== {' '.join(step)} ===")
        result = subprocess.run([str(PYTHON), *step], cwd=ROOT)
        if result.returncode != 0:
            print(f"FAILED: {' '.join(step)}", file=sys.stderr)
            return result.returncode
    print("\nAll steps completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
