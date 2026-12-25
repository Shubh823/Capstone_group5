import shutil
import sqlite3
from pathlib import Path

import pytest


def _clone_db(tmp_path: Path) -> sqlite3.Connection:
    src = Path(__file__).resolve().parent.parent / "data" / "newspaper.db"
    dst = tmp_path / "test_copy.db"
    shutil.copy2(src, dst)
    conn = sqlite3.connect(str(dst))
    conn.row_factory = sqlite3.Row
    return conn


def test_default_week_window(db_conn):
    rows = {r["edition"]: (r["week_start"], r["week_end"]) for r in db_conn.execute("SELECT * FROM v_week_window").fetchall()}
    assert rows["Past"] == ("2026-12-14", "2026-12-20")
    assert rows["Current"] == ("2026-12-21", "2026-12-27")
    assert rows["Next"] == ("2026-12-28", "2027-01-03")


def test_sunday_vs_monday_and_year_change(tmp_path):
    conn = _clone_db(tmp_path)
    try:
        # Sunday 2026-12-20 belongs to Mon 2026-12-14 .. Sun 2026-12-20
        conn.execute("UPDATE settings SET value = '2026-12-20' WHERE key = 'as_of_date'")
        rows = {r["edition"]: (r["week_start"], r["week_end"]) for r in conn.execute("SELECT * FROM v_week_window").fetchall()}
        assert rows["Current"] == ("2026-12-14", "2026-12-20")
        assert rows["Next"] == ("2026-12-21", "2026-12-27")

        # Monday 2026-12-21 rolls into the next week
        conn.execute("UPDATE settings SET value = '2026-12-21' WHERE key = 'as_of_date'")
        rows = {r["edition"]: (r["week_start"], r["week_end"]) for r in conn.execute("SELECT * FROM v_week_window").fetchall()}
        assert rows["Current"] == ("2026-12-21", "2026-12-27")
        assert rows["Next"] == ("2026-12-28", "2027-01-03")

        # Year change: Friday 2027-01-01 belongs to Mon 2026-12-28 .. Sun 2027-01-03
        conn.execute("UPDATE settings SET value = '2027-01-01' WHERE key = 'as_of_date'")
        rows = {r["edition"]: (r["week_start"], r["week_end"]) for r in conn.execute("SELECT * FROM v_week_window").fetchall()}
        assert rows["Current"] == ("2026-12-28", "2027-01-03")
        assert rows["Past"] == ("2026-12-21", "2026-12-27")
        assert rows["Next"] == ("2027-01-04", "2027-01-10")
    finally:
        conn.close()


def test_freshness_stale_and_no_data_messages(tmp_path):
    conn = _clone_db(tmp_path)
    try:
        # With default as_of_date 2026-12-23, copilot_model_day ends 2026-12-22 (partway through Current week)
        row = conn.execute(
            "SELECT freshness_status FROM v_source_freshness WHERE dataset = 'copilot_model_day' AND edition = 'Current'"
        ).fetchone()
        assert row["freshness_status"] == "Data not updated since 2026-12-22"

        # Next edition for activity data has no data for that future period
        next_row = conn.execute(
            "SELECT freshness_status FROM v_source_freshness WHERE dataset = 'copilot_model_day' AND edition = 'Next'"
        ).fetchone()
        assert next_row["freshness_status"] == "No data for this period"

        # Move as_of_date far ahead to verify stale message for Past edition
        conn.execute("UPDATE settings SET value = '2027-02-01' WHERE key = 'as_of_date'")
        stale_row = conn.execute(
            "SELECT freshness_status FROM v_source_freshness WHERE dataset = 'pull_requests_merged' AND edition = 'Past'"
        ).fetchone()
        assert stale_row["freshness_status"].startswith("Data not updated since ")
    finally:
        conn.close()
