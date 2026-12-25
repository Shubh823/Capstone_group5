from pathlib import Path

import yaml


ROOT_DIR = Path(__file__).resolve().parent.parent


def test_every_role_view_exists_and_has_source_lineage(db_conn):
    roles_cfg = yaml.safe_load((ROOT_DIR / "config" / "roles.yaml").read_text(encoding="utf-8"))
    for role_name, cfg in roles_cfg["roles"].items():
        for view_name in cfg["views"]:
            cols = [
                r["name"]
                for r in db_conn.execute(f"PRAGMA table_info({view_name})").fetchall()
            ]
            assert cols, f"View {view_name} does not exist"
            for required in ("edition", "grain", "source_file", "source_sheet", "source_row"):
                assert required in cols, f"View {view_name} missing column '{required}'"

            null_lineage = db_conn.execute(
                f"SELECT COUNT(*) FROM {view_name} WHERE source_file IS NULL OR source_sheet IS NULL OR source_row IS NULL"
            ).fetchone()[0]
            assert null_lineage == 0, f"View {view_name} has {null_lineage} rows with NULL source lineage"


def test_sprint_names_normalized(db_conn):
    for tbl, col in [
        ("work_item", "current_sprint"),
        ("committed_points", "sprint_name"),
        ("sprint_stability", "sprint_name"),
        ("burndown", "sprint_name"),
        ("flow", "sprint_name"),
        ("copilot_cost", "sprint_name"),
    ]:
        bad = db_conn.execute(
            f"SELECT COUNT(*) FROM {tbl} WHERE {col} LIKE '%\\%'"
        ).fetchone()[0]
        assert bad == 0, f"{tbl}.{col} still has unnormalized backslash sprint names ({bad} rows)"
