"""SQLAlchemy + SQLite persistence layer: deterministic rebuild from scratch."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text


def rebuild_database(
    db_path: Path,
    schema_sql_path: Path,
    views_sql_path: Path,
    tables: dict[str, list[dict[str, Any]]],
    agile_team_default: str,
) -> None:
    """Drop/recreate data/newspaper.db from scratch, bulk load rows, and create views."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    # Store agile_team default in settings so SQL views stay config-driven
    settings_rows = tables.setdefault("settings", [])
    if not any(r["key"] == "agile_team_default" for r in settings_rows):
        settings_rows.append(
            {
                "key": "agile_team_default",
                "value": agile_team_default,
                "description": "Default team filter for v_agile_team_* views (from config/roles.yaml)",
            }
        )

    schema_sql = schema_sql_path.read_text(encoding="utf-8")
    views_sql = views_sql_path.read_text(encoding="utf-8")

    # Use sqlite3 executescript for reliable DDL creation
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()

    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    insert_order = [
        "settings",
        "team",
        "sprint",
        "role",
        "persona_metric",
        "team_repo",
        "work_item",
        "work_item_dependency",
        "committed_points",
        "sprint_stability",
        "stability_event",
        "burndown",
        "capacity",
        "day_off",
        "process_adherence",
        "adherence_violation",
        "flow",
        "flow_state_interval",
        "backlog_snapshot",
        "delivery_performance",
        "pull_request",
        "pr_reviewer",
        "pr_work_item",
        "commit_sprint_repo",
        "commit_sprint_author",
        "merged_pr_activity",
        "copilot_contribution_sprint",
        "copilot_model_sprint",
        "copilot_model_day",
        "copilot_developer_day",
        "copilot_cost",
        "source_freshness",
        "load_issue",
    ]

    with engine.begin() as sa_conn:
        sa_conn.execute(text("PRAGMA foreign_keys = OFF;"))
        for tbl in insert_order:
            rows = tables.get(tbl, [])
            if not rows:
                continue
            cols = list(rows[0].keys())
            col_list = ", ".join(cols)
            placeholders = ", ".join(f":{c}" for c in cols)
            stmt = text(f"INSERT INTO {tbl} ({col_list}) VALUES ({placeholders})")
            sa_conn.execute(stmt, rows)

    engine.dispose()

    # Apply views via sqlite3 executescript
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(views_sql)
        conn.commit()
    finally:
        conn.close()
