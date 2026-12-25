import pytest


def test_net_copilot_cost_by_sprint_and_daily_sum(db_conn):
    expected = {
        "Sprint 22": 30529.61,
        "Sprint 23": 11633.99,
        "Sprint 24": 16941.00,
    }
    rows = db_conn.execute(
        "SELECT sprint_name, net_usd FROM copilot_cost WHERE breakdown = 'sprint'"
    ).fetchall()
    sprint_costs = {r["sprint_name"]: round(r["net_usd"], 2) for r in rows}

    for sp_name, exp_val in expected.items():
        assert sprint_costs.get(sp_name) == exp_val, f"{sp_name}: expected {exp_val}, got {sprint_costs.get(sp_name)}"

        # Verify daily sum in that sprint window matches sprint total
        sp_dates = db_conn.execute(
            "SELECT DISTINCT start_date, end_date FROM sprint WHERE sprint_name = ? LIMIT 1",
            (sp_name,),
        ).fetchone()
        daily_sum = db_conn.execute(
            "SELECT SUM(net_usd) FROM copilot_cost WHERE breakdown = 'date' AND day_date BETWEEN ? AND ?",
            (sp_dates["start_date"], sp_dates["end_date"]),
        ).fetchone()[0]
        assert round(daily_sum, 2) == exp_val, f"{sp_name} daily sum mismatch: {daily_sum} vs {exp_val}"


def test_total_commits_by_sprint(db_conn):
    expected = {
        "Sprint 22": 66,
        "Sprint 23": 71,
        "Sprint 24": 48,
    }
    rows = db_conn.execute(
        "SELECT sprint_name, SUM(commits) AS total FROM commit_sprint_repo GROUP BY sprint_name"
    ).fetchall()
    actual = {r["sprint_name"]: r["total"] for r in rows}
    assert actual == expected


def test_model_interactions_by_sprint(db_conn):
    expected = {
        "Sprint 22": 34781,
        "Sprint 23": 30298,
        "Sprint 24": 6266,
    }
    rows = db_conn.execute(
        "SELECT sprint_name, SUM(interactions) AS total FROM copilot_model_sprint GROUP BY sprint_name"
    ).fetchall()
    actual = {r["sprint_name"]: r["total"] for r in rows}
    assert actual == expected


def test_past_week_completed_work_items_and_merged_prs(db_conn):
    completed = db_conn.execute(
        """
        SELECT COUNT(*) FROM work_item wi
        JOIN v_week_window w ON w.edition = 'Past'
        WHERE wi.status_group = 'done'
          AND date(wi.completed_date) BETWEEN w.week_start AND w.week_end
        """
    ).fetchone()[0]
    merged = db_conn.execute(
        """
        SELECT COUNT(*) FROM pull_request p
        JOIN v_week_window w ON w.edition = 'Past'
        WHERE p.is_merged = 1
          AND date(p.merged_at) BETWEEN w.week_start AND w.week_end
        """
    ).fetchone()[0]
    assert completed == 262, f"Expected 262 completed work items in Past week, got {completed}"
    assert merged == 25, f"Expected 25 merged PRs in Past week, got {merged}"


def test_outlier_pr_flagged_and_adjusted_copilot_share(db_conn):
    outliers = db_conn.execute(
        "SELECT sprint_name, repo, additions FROM merged_pr_activity WHERE is_outlier_gt_500k = 1"
    ).fetchall()
    assert len(outliers) >= 1
    assert any(r["repo"] == "onboarding-web" and r["sprint_name"] == "Sprint 23" for r in outliers)

    s23 = db_conn.execute(
        "SELECT lines_added_total, adjusted_lines_added_total, copilot_contribution_pct, adjusted_copilot_contribution_pct "
        "FROM copilot_contribution_sprint WHERE sprint_name = 'Sprint 23'"
    ).fetchone()
    assert s23["adjusted_lines_added_total"] < s23["lines_added_total"]
    assert s23["adjusted_copilot_contribution_pct"] > s23["copilot_contribution_pct"]
