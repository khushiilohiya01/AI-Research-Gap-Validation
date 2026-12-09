"""
Add verified-metadata columns to the papers table without touching existing rows.

    python scripts/migrate_add_paper_metadata.py

Safe to run more than once: columns that already exist are skipped.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.config import settings  # noqa: E402

NEW_COLUMNS = [
    ("publication_month", "INTEGER"),
    ("venue", "TEXT"),
    ("paper_type", "VARCHAR(32)"),
    ("datasets_used", "JSON"),
    ("keywords", "JSON"),
    ("file_hash", "VARCHAR(64)"),
]


def migrate(db_path: Path) -> list:
    """Add any missing columns to papers; returns the names that were added."""
    con = sqlite3.connect(db_path)
    try:
        existing = {row[1] for row in con.execute("PRAGMA table_info(papers)")}
        if not existing:
            raise SystemExit(f"No papers table in {db_path}")
        added = []
        for name, sql_type in NEW_COLUMNS:
            if name not in existing:
                con.execute(f"ALTER TABLE papers ADD COLUMN {name} {sql_type}")
                added.append(name)
        if "file_hash" in added or "file_hash" in existing:
            con.execute("CREATE INDEX IF NOT EXISTS ix_papers_file_hash ON papers (file_hash)")
        con.commit()
        return added
    finally:
        con.close()


if __name__ == "__main__":
    url = settings.DATABASE_URL
    if not url.startswith("sqlite:///"):
        raise SystemExit(f"Only SQLite is supported by this script, got {url}")
    path = Path(url[len("sqlite:///"):])
    added = migrate(path)
    print(f"{path}: added {added or 'nothing (already up to date)'}")
