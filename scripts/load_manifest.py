"""
Copy the verified values in data/manifest.csv onto the papers already in the database.

    python scripts/migrate_add_paper_metadata.py   # once, adds the new columns
    python scripts/load_manifest.py

Rows are matched by file name and keep their paper_ids; passages and summaries are not
touched. Prints every value that changed (old -> new). Restart the backend afterwards so
the search index is rebuilt from the updated rows.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from backend.app.database import SessionLocal  # noqa: E402
from backend.app.services.ingestion import PaperIngestionService  # noqa: E402

if __name__ == "__main__":
    db = SessionLocal()
    try:
        results = PaperIngestionService().apply_manifest_to_existing(db)
    finally:
        db.close()
    changes = results.pop("changes")
    print(json.dumps(results, indent=1, ensure_ascii=False))
    print(f"{len(changes)} values changed:")
    for c in changes:
        print(f"  {c['paper_id']} {c['field']}: {c['old']!r} -> {c['new']!r}")
