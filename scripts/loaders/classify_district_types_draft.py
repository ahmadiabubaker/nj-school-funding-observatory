"""Draft, name-pattern district-type classification.

This is a heuristic placeholder, not the frozen classification rule in
docs/decisions.md ("Verify regular-operating-district classification and
list exclusions from each source"). It sets district_type from name
substrings and explicitly leaves type_verified = FALSE, so any query
filtering on type_verified correctly excludes everything until a real
verification pass (against NJDOE's own district-type list) replaces it.

Run only to unblock queries that need *some* district_type value during
early development; do not cite its output as a verified cohort rule.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.loaders.common import connect

RULES = [
    ("charter", lambda code, name: code.startswith("80-")),
    ("special_services", lambda code, name: "special services" in name.lower()),
    ("educational_services", lambda code, name: "educational services" in name.lower()),
    ("county_vocational", lambda code, name: "vocational" in name.lower()),
]


def main() -> int:
    conn = connect()
    try:
        rows = conn.execute("SELECT district_code, name FROM district").fetchall()
        counts = {"regular_operating": 0}
        for code, name in rows:
            label = "regular_operating"
            for rule_label, predicate in RULES:
                if predicate(code, name or ""):
                    label = rule_label
                    break
            counts[label] = counts.get(label, 0) + 1
            conn.execute(
                "UPDATE district SET district_type = %s, type_verified = FALSE WHERE district_code = %s",
                (label, code),
            )
        conn.commit()
        print("Draft classification applied (type_verified left FALSE):")
        for label, n in sorted(counts.items(), key=lambda kv: -kv[1]):
            print(f"  {label}: {n}")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
