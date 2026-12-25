import sqlite3
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "newspaper.db"


@pytest.fixture(scope="session")
def db_conn():
    assert DB_PATH.exists(), f"Database not found at {DB_PATH}. Run `python -m pipeline.build` first."
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()
