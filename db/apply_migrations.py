"""Apply db/migrations/*.sql, in filename order, inside one transaction each.

Usage:
    .venv/Scripts/python.exe db/apply_migrations.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = ROOT / "db" / "migrations"


def main() -> int:
    load_dotenv(ROOT / ".env")
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set. Copy .env.example to .env first.", file=sys.stderr)
        return 1

    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not migration_files:
        print(f"No migration files found under {MIGRATIONS_DIR}", file=sys.stderr)
        return 1

    with psycopg.connect(database_url) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migration (
                filename TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.commit()

        applied = {row[0] for row in conn.execute("SELECT filename FROM schema_migration")}

        for path in migration_files:
            if path.name in applied:
                print(f"skip  {path.name} (already applied)")
                continue
            sql = path.read_text(encoding="utf-8")
            print(f"apply {path.name}")
            with conn.transaction():
                conn.execute(sql)
                conn.execute(
                    "INSERT INTO schema_migration (filename) VALUES (%s)",
                    (path.name,),
                )
            print(f"ok    {path.name}")

    print("Migrations complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
