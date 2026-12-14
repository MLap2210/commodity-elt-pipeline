"""Lightweight SQL runner utility used by Airflow ELT tasks (Member 2)."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg

SQL_DIR = Path(__file__).resolve().parent / "sql"


def run_sql_file(filename: str, database_url: str | None = None) -> None:
    """Execute a transformation SQL file from transform/sql/ inside a single transaction."""
    db_url = database_url or os.environ.get("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL environment variable is required")

    sql_path = SQL_DIR / filename
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL file not found: {sql_path}")

    sql_text = sql_path.read_text(encoding="utf-8")
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_text)
        conn.commit()
