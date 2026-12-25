import pytest


EXPECTED_COUNTS = [
    ("work_item", 1670),
    ("pull_request", 99),
    ("copilot_developer_day", 1239),
    ("copilot_model_day", 267),
    ("stability_event", 233),
    ("burndown", 572),
    ("flow", 1070),
    ("committed_points", 101),
    ("sprint_stability", 101),
    ("process_adherence", 970),
    ("backlog_snapshot", 38),
]


@pytest.mark.parametrize("table,expected", EXPECTED_COUNTS)
def test_table_row_counts(db_conn, table, expected):
    actual = db_conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    assert actual == expected, f"{table}: expected {expected}, got {actual}"


def test_pull_request_state_breakdown(db_conn):
    merged = db_conn.execute("SELECT COUNT(*) FROM pull_request WHERE is_merged = 1").fetchone()[0]
    open_prs = db_conn.execute("SELECT COUNT(*) FROM pull_request WHERE state = 'open' AND is_merged = 0").fetchone()[0]
    closed_unmerged = db_conn.execute("SELECT COUNT(*) FROM pull_request WHERE state = 'closed' AND is_merged = 0").fetchone()[0]
    assert merged == 85
    assert open_prs == 3
    assert closed_unmerged == 11
