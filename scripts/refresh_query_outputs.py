"""Execute the four saved SQL examples and save their current result rows."""

from __future__ import annotations

import csv
from pathlib import Path

from scripts.loaders.common import connect

ROOT = Path(__file__).resolve().parents[1]
QUERIES = ROOT / "db" / "queries"
OUTPUT = ROOT / "data" / "audit" / "query_output"


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with connect() as conn, conn.cursor() as cursor:
        for source in sorted(QUERIES.glob("0[1-4]_*.sql")):
            cursor.execute(source.read_text(encoding="utf-8"))
            target = OUTPUT / f"{source.stem}.txt"
            with target.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter="\t")
                writer.writerow([column.name for column in cursor.description])
                rows = cursor.fetchall()
                writer.writerows(rows)
            print(f"{source.name}: {len(rows)} rows -> {target}")


if __name__ == "__main__":
    main()
