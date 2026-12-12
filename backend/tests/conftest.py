"""
Tests never write into the real database.

Before any test imports the app, the real database (backend/research_gap.db) is copied to a temporary
folder and DATABASE_URL points the app at the copy. Tests still search the real papers and passages,
but every row they add (chat messages, sessions, comparison runs ...) goes into the copy, which is
deleted when the test run ends.
"""
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

REAL_DB = Path(__file__).resolve().parents[1] / "research_gap.db"

if "DATABASE_URL" not in os.environ:
    if not REAL_DB.exists():
        raise RuntimeError(f"The tests need the paper database at {REAL_DB}; run the ingestion first.")
    _tmp_dir = tempfile.mkdtemp(prefix="research_gap_tests_")
    _test_db = Path(_tmp_dir) / "test.db"
    # sqlite's backup API gives a consistent copy even while the backend is running.
    with sqlite3.connect(REAL_DB) as src, sqlite3.connect(_test_db) as dst:
        src.backup(dst)
    src.close()
    dst.close()
    os.environ["DATABASE_URL"] = f"sqlite:///{_test_db.as_posix()}"
else:
    _tmp_dir = None


def pytest_unconfigure(config):
    """Close the app's connections to the copy (Windows locks open files), then delete it."""
    if _tmp_dir is None:
        return
    try:
        from backend.app.database import engine
        engine.dispose()
    except Exception:
        pass
    shutil.rmtree(_tmp_dir, ignore_errors=True)
