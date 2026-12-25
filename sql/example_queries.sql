-- Example queries for "Innovative Newspaper by Role"
-- At least 3 queries per role. Never add different copilot_cost breakdowns together.

-- =========================================================================
-- 1. DevOps
-- =========================================================================

-- 1a. PRs opened, merged, and pending per edition
SELECT edition, pr_event_type, COUNT(*) AS pr_count,
       SUM(flag_large_pr) AS large_prs,
       SUM(flag_self_merged) AS self_merged,
       SUM(flag_merged_no_approval) AS merged_no_approval
FROM v_devops_prs
GROUP BY edition, pr_event_type
ORDER BY edition, pr_event_type;

-- 1b. Average PR cycle, pickup, and review time (hours) for merged PRs
SELECT edition, team_name, COUNT(*) AS merged_prs,
       ROUND(AVG(cycle_time_hrs), 2) AS avg_cycle_hrs,
       ROUND(AVG(pickup_time_hrs), 2) AS avg_pickup_hrs,
       ROUND(AVG(review_time_hrs), 2) AS avg_review_hrs
FROM v_devops_pr_times
GROUP BY edition, team_name
ORDER BY edition, team_name;

-- 1c. Sprint-level commits (explicitly sprint grain, never split into weeks)
SELECT DISTINCT edition, grain, sprint_name, repo, team_name, commits, additions, deletions
FROM v_devops_commits_by_sprint
WHERE edition = 'Past'
ORDER BY commits DESC;

-- 1d. Daily Copilot model interactions & code generations
SELECT edition, model, SUM(interactions) AS interactions, SUM(code_generations) AS code_generations
FROM v_devops_copilot_usage
GROUP BY edition, model
ORDER BY edition, interactions DESC;

-- =========================================================================
-- 2. Scrum Master
-- =========================================================================

-- 2a. Completed items (Past/Current) and planned open items due (Next)
SELECT edition, team_name, COUNT(*) AS item_count, ROUND(SUM(COALESCE(sp, 0)), 1) AS total_sp
FROM v_scrum_master_sprint_items
GROUP BY edition, team_name
ORDER BY edition, total_sp DESC;

-- 2b. Sprint stability and disagreements with stability events
SELECT edition, grain, team_name, sprint_name, day1_committed_sp, abs_delta_sp,
       stability_pct, events_abs_delta_sp, disagrees_with_events_flag
FROM v_scrum_master_stability
WHERE has_data = 1
ORDER BY edition, stability_pct ASC;

-- 2c. People whose daily capacity exceeds 8 hours
SELECT edition, team_name, sprint_name, COUNT(DISTINCT person_name) AS over_8h_people
FROM v_scrum_master_capacity
WHERE exceeds_8h_flag = 1
GROUP BY edition, team_name, sprint_name
ORDER BY edition, team_name;

-- 2d. Process adherence violations (NULL violation_pct means "No data")
SELECT edition, team_name, sprint_name, parameter, violation_count,
       total_applicable, violation_pct, data_status
FROM v_scrum_master_process_adherence
WHERE edition = 'Past' AND violation_count > 0
ORDER BY violation_pct DESC;

-- =========================================================================
-- 3. CXO
-- =========================================================================

-- 3a. Committed vs completed story points by organization and team (sprint grain)
SELECT edition, grain, organization, team_name, sprint_name,
       committed_points, completed_points, capacity_points, disagrees_with_work_items_flag
FROM v_cxo_committed_vs_completed
WHERE has_data = 1
ORDER BY edition, organization, team_name;

-- 3b. Delivery health snapshot summary (multi-sprint)
SELECT grain, dataset, organization, team_name, metric_x, metric_y, label_x, label_y, meta_sprints_used
FROM v_cxo_delivery_health
LIMIT 25;

-- 3c. Backlog snapshot across teams
SELECT organization, team_name, total_sp, remain_sp, tech_debt_sp, avg_velocity, sprints_required
FROM v_cxo_backlog
ORDER BY remain_sp DESC;

-- 3d. Headline net Copilot cost by team group (single breakdown: team_sprint)
SELECT edition, grain, sprint_name, team_group,
       ROUND(SUM(net_usd), 2) AS net_usd,
       ROUND(SUM(gross_usd), 2) AS gross_usd,
       ROUND(SUM(discount_usd), 2) AS discount_usd
FROM v_cxo_copilot_cost
GROUP BY edition, grain, sprint_name, team_group
ORDER BY edition, net_usd DESC;

-- =========================================================================
-- 4. Product Manager
-- =========================================================================

-- 4a. Features and User Stories with target dates in each edition
SELECT edition, team_name, issue_type, status_group, COUNT(*) AS items,
       ROUND(SUM(COALESCE(sp, 0)), 1) AS total_sp
FROM v_product_manager_features_vs_target
GROUP BY edition, team_name, issue_type, status_group
ORDER BY edition, team_name;

-- 4b. Release progress summary
SELECT release, team_name, status_group, COUNT(*) AS items, ROUND(SUM(COALESCE(sp, 0)), 1) AS total_sp
FROM v_product_manager_releases
GROUP BY release, team_name, status_group
ORDER BY release, team_name, status_group;

-- 4c. Open items due next week
SELECT team_name, release, issue_type, work_item_id, title, sp, status, target_date
FROM v_product_manager_due_next_week
ORDER BY target_date ASC, team_name;

-- 4d. Cross-item dependencies with missing targets flagged
SELECT team_name, relation_type, work_item_id, related_work_item_id,
       work_item_status_group, related_status_group, related_missing_flag
FROM v_product_manager_dependencies
ORDER BY related_missing_flag DESC, team_name;

-- =========================================================================
-- 5. Agile Team (defaults to MosaicHub via config/roles.yaml)
-- =========================================================================

-- 5a. Completed and open work items for the Agile Team
SELECT edition, status_group, COUNT(*) AS items, ROUND(SUM(COALESCE(sp, 0)), 1) AS total_sp
FROM v_agile_team_work_items
GROUP BY edition, status_group
ORDER BY edition, status_group;

-- 5b. Daily burndown for the Agile Team
SELECT edition, sprint_name, day_date, sp_remaining, hours_remaining
FROM v_agile_team_burndown
ORDER BY day_date ASC;

-- 5c. Agile Team PR activity
SELECT edition, repo, pr_number, title, state, is_merged, cycle_time_hrs, changed_lines
FROM v_agile_team_prs
ORDER BY edition, created_at DESC;

-- 5d. Agile Team daily Copilot usage (filtered through team_repo)
SELECT edition, repo, SUM(tokens) AS total_tokens, SUM(interactions) AS total_interactions,
       SUM(lines_added) AS lines_added, SUM(lines_deleted) AS lines_deleted
FROM v_agile_team_copilot_usage
GROUP BY edition, repo
ORDER BY edition, total_tokens DESC;
