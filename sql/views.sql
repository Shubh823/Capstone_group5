-- Analytical & role-specific views for "Innovative Newspaper by Role"
-- Weeks are computed dynamically from settings.as_of_date (Monday-Sunday).

-- =========================================================================
-- Dynamic Week Window & Source Freshness
-- =========================================================================

DROP VIEW IF EXISTS v_week_window;
CREATE VIEW v_week_window AS
WITH base AS (
    SELECT value AS as_of_date,
           (CAST(strftime('%w', value) AS INTEGER) + 6) % 7 AS days_since_monday
    FROM settings
    WHERE key = 'as_of_date'
),
cur AS (
    SELECT as_of_date,
           date(as_of_date, '-' || days_since_monday || ' days') AS cur_start,
           date(as_of_date, '+' || (6 - days_since_monday) || ' days') AS cur_end
    FROM base
)
SELECT 'Past' AS edition,
       date(cur_start, '-7 days') AS week_start,
       date(cur_end, '-7 days') AS week_end,
       as_of_date
FROM cur
UNION ALL
SELECT 'Current' AS edition,
       cur_start AS week_start,
       cur_end AS week_end,
       as_of_date
FROM cur
UNION ALL
SELECT 'Next' AS edition,
       date(cur_start, '+7 days') AS week_start,
       date(cur_end, '+7 days') AS week_end,
       as_of_date
FROM cur;

DROP VIEW IF EXISTS v_source_freshness;
CREATE VIEW v_source_freshness AS
SELECT sf.dataset,
       sf.grain,
       w.edition,
       w.week_start,
       w.week_end,
       sf.latest_date,
       sf.is_future_planned,
       CASE
           WHEN sf.latest_date IS NULL THEN 'No data for this period'
           WHEN sf.grain = 'snapshot' THEN 'OK'
           WHEN w.edition = 'Next' AND sf.is_future_planned = 0 AND sf.latest_date < w.week_start THEN 'No data for this period'
           WHEN sf.latest_date < w.week_start THEN 'Data not updated since ' || sf.latest_date
           WHEN sf.latest_date < w.week_end AND w.edition IN ('Past', 'Current') THEN 'Data not updated since ' || sf.latest_date
           ELSE 'OK'
       END AS freshness_status,
       sf.notes,
       sf.source_file
FROM source_freshness sf
CROSS JOIN v_week_window w;

-- =========================================================================
-- DEVOPS VIEWS
-- =========================================================================

DROP VIEW IF EXISTS v_devops_prs;
CREATE VIEW v_devops_prs AS
SELECT w.edition,
       'pr_event_daily' AS grain,
       p.team_name,
       p.repo,
       p.pr_number,
       p.title,
       p.state,
       p.is_merged,
       p.created_at,
       p.merged_at,
       p.additions,
       p.deletions,
       p.changed_lines,
       p.human_reviewer_count,
       p.flag_large_pr,
       p.flag_self_merged,
       p.flag_merged_no_approval,
       p.flag_created_before_window,
       CASE
           WHEN p.is_merged = 1 AND date(p.merged_at) BETWEEN w.week_start AND w.week_end THEN 'merged'
           WHEN date(p.created_at) BETWEEN w.week_start AND w.week_end THEN 'opened'
           WHEN p.state = 'open' AND w.edition IN ('Current', 'Next') THEN 'pending'
       END AS pr_event_type,
       p.source_file,
       p.source_sheet,
       p.source_row
FROM pull_request p
JOIN v_week_window w
  ON (
      (p.is_merged = 1 AND date(p.merged_at) BETWEEN w.week_start AND w.week_end)
      OR (date(p.created_at) BETWEEN w.week_start AND w.week_end)
      OR (p.state = 'open' AND w.edition IN ('Current', 'Next'))
  );

DROP VIEW IF EXISTS v_devops_pr_times;
CREATE VIEW v_devops_pr_times AS
SELECT w.edition,
       'pr_merged_daily' AS grain,
       p.team_name,
       p.repo,
       p.pr_number,
       p.merged_at,
       p.cycle_time_hrs,
       p.pickup_time_hrs,
       p.human_pickup_time_hrs,
       p.review_time_hrs,
       p.rework_commits,
       p.rework_rate,
       p.human_reviewer_count,
       p.source_file,
       p.source_sheet,
       p.source_row
FROM pull_request p
JOIN v_week_window w
  ON p.is_merged = 1
 AND date(p.merged_at) BETWEEN w.week_start AND w.week_end;

DROP VIEW IF EXISTS v_devops_commits_by_sprint;
CREATE VIEW v_devops_commits_by_sprint AS
SELECT w.edition,
       'sprint' AS grain,
       c.sprint_name,
       c.start_date,
       c.end_date,
       c.repo,
       tr.team_name,
       c.commits,
       c.additions,
       c.deletions,
       c.source_file,
       c.source_sheet,
       c.source_row
FROM commit_sprint_repo c
LEFT JOIN team_repo tr ON tr.repo = c.repo
JOIN v_week_window w
  ON c.start_date <= w.week_end
 AND c.end_date >= w.week_start;

DROP VIEW IF EXISTS v_devops_flow_time;
CREATE VIEW v_devops_flow_time AS
SELECT w.edition,
       'sprint' AS grain,
       f.work_item_id,
       f.team_name,
       f.source_team,
       f.sprint_name,
       f.issue_type,
       f.current_state,
       f.new_hrs,
       f.refined_hrs,
       f.active_hrs,
       f.resolved_hrs,
       f.reopened_hrs,
       f.testing_hrs,
       f.closed_hrs,
       f.total_cycle_time_hrs,
       f.source_file,
       f.source_sheet,
       f.source_row
FROM flow f
JOIN (
    SELECT DISTINCT sprint_name, start_date, end_date
    FROM sprint
    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
) sp ON sp.sprint_name = f.sprint_name
JOIN v_week_window w
  ON sp.start_date <= w.week_end
 AND sp.end_date >= w.week_start;

DROP VIEW IF EXISTS v_devops_copilot_usage;
CREATE VIEW v_devops_copilot_usage AS
SELECT w.edition,
       'daily' AS grain,
       m.day_date,
       m.sprint_name,
       m.model,
       m.code_generations,
       m.interactions,
       m.source_file,
       m.source_sheet,
       m.source_row
FROM copilot_model_day m
JOIN v_week_window w
  ON m.day_date BETWEEN w.week_start AND w.week_end;

DROP VIEW IF EXISTS v_devops_copilot_cost;
CREATE VIEW v_devops_copilot_cost AS
SELECT w.edition,
       'daily' AS grain,
       c.breakdown,
       c.day_date,
       c.team_group,
       c.currency,
       c.gross_usd,
       c.net_usd,
       c.discount_usd,
       c.quantity,
       c.source_file,
       c.source_sheet,
       c.source_row
FROM copilot_cost c
JOIN v_week_window w
  ON c.breakdown = 'date'
 AND c.day_date BETWEEN w.week_start AND w.week_end;

-- =========================================================================
-- SCRUM MASTER VIEWS
-- =========================================================================

DROP VIEW IF EXISTS v_scrum_master_sprint_items;
CREATE VIEW v_scrum_master_sprint_items AS
SELECT w.edition,
       'daily_or_planned' AS grain,
       wi.id AS work_item_id,
       wi.team_name,
       wi.current_sprint,
       wi.issue_type,
       wi.title,
       wi.sp,
       wi.status,
       wi.status_group,
       wi.completed_date,
       wi.target_date,
       wi.parent_missing_flag,
       wi.source_file,
       wi.source_sheet,
       wi.source_row
FROM work_item wi
JOIN v_week_window w
  ON (
      (w.edition IN ('Past', 'Current') AND wi.status_group = 'done' AND date(wi.completed_date) BETWEEN w.week_start AND w.week_end)
      OR (w.edition = 'Next' AND wi.status_group IN ('in_progress', 'not_started') AND date(wi.target_date) BETWEEN w.week_start AND w.week_end)
  );

DROP VIEW IF EXISTS v_scrum_master_burndown;
CREATE VIEW v_scrum_master_burndown AS
SELECT w.edition,
       'daily' AS grain,
       b.team_name,
       b.sprint_name,
       b.day_date,
       b.sp_remaining,
       b.hours_remaining,
       b.source_file,
       b.source_sheet,
       b.source_row
FROM burndown b
JOIN v_week_window w
  ON b.day_date BETWEEN w.week_start AND w.week_end;

DROP VIEW IF EXISTS v_scrum_master_stability;
CREATE VIEW v_scrum_master_stability AS
SELECT w.edition,
       'sprint' AS grain,
       ss.team_name,
       ss.sprint_name,
       ss.day1_committed_sp,
       ss.abs_delta_sp,
       ss.stability_pct,
       ss.has_data,
       ss.events_abs_delta_sp,
       ss.disagrees_with_events_flag,
       ss.source_file,
       ss.source_sheet,
       ss.source_row
FROM sprint_stability ss
JOIN (
    SELECT DISTINCT sprint_name, start_date, end_date
    FROM sprint
    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
) sp ON sp.sprint_name = ss.sprint_name
JOIN v_week_window w
  ON sp.start_date <= w.week_end
 AND sp.end_date >= w.week_start;

DROP VIEW IF EXISTS v_scrum_master_capacity;
CREATE VIEW v_scrum_master_capacity AS
SELECT w.edition,
       'sprint' AS grain,
       c.team_name,
       c.sprint_name,
       c.person_name,
       c.activity,
       c.capacity_per_day,
       c.daily_total_for_person,
       c.exceeds_8h_flag,
       c.source_file,
       c.source_sheet,
       c.source_row
FROM capacity c
JOIN (
    SELECT DISTINCT sprint_name, start_date, end_date
    FROM sprint
    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
) sp ON sp.sprint_name = c.sprint_name
JOIN v_week_window w
  ON sp.start_date <= w.week_end
 AND sp.end_date >= w.week_start;

DROP VIEW IF EXISTS v_scrum_master_process_adherence;
CREATE VIEW v_scrum_master_process_adherence AS
SELECT w.edition,
       'sprint' AS grain,
       pa.team_name,
       pa.sprint_name,
       pa.parameter,
       pa.violation_count,
       pa.total_applicable,
       pa.violation_pct,
       CASE WHEN pa.total_applicable = 0 THEN 'No data' ELSE 'OK' END AS data_status,
       pa.source_file,
       pa.source_sheet,
       pa.source_row
FROM process_adherence pa
JOIN (
    SELECT DISTINCT sprint_name, start_date, end_date
    FROM sprint
    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
) sp ON sp.sprint_name = pa.sprint_name
JOIN v_week_window w
  ON sp.start_date <= w.week_end
 AND sp.end_date >= w.week_start;

-- =========================================================================
-- CXO VIEWS
-- =========================================================================

DROP VIEW IF EXISTS v_cxo_committed_vs_completed;
CREATE VIEW v_cxo_committed_vs_completed AS
SELECT w.edition,
       'sprint' AS grain,
       cp.team_name,
       t.organization,
       cp.sprint_name,
       cp.committed_points,
       cp.completed_points,
       cp.capacity_points,
       cp.has_data,
       cp.work_item_done_sp,
       cp.disagrees_with_work_items_flag,
       cp.source_file,
       cp.source_sheet,
       cp.source_row
FROM committed_points cp
LEFT JOIN team t ON t.team_key = cp.team_key
JOIN (
    SELECT DISTINCT sprint_name, start_date, end_date
    FROM sprint
    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
) sp ON sp.sprint_name = cp.sprint_name
JOIN v_week_window w
  ON sp.start_date <= w.week_end
 AND sp.end_date >= w.week_start;

DROP VIEW IF EXISTS v_cxo_delivery_health;
CREATE VIEW v_cxo_delivery_health AS
SELECT 'Current' AS edition,
       'multi_sprint_snapshot' AS grain,
       dp.dataset,
       dp.team_name,
       t.organization,
       dp.project,
       dp.metric_x,
       dp.metric_y,
       dp.label_x,
       dp.label_y,
       dp.meta_sprints_used,
       dp.source_file,
       dp.source_sheet,
       dp.source_row
FROM delivery_performance dp
LEFT JOIN team t ON t.team_key = dp.team_key;

DROP VIEW IF EXISTS v_cxo_backlog;
CREATE VIEW v_cxo_backlog AS
SELECT 'Current' AS edition,
       'snapshot' AS grain,
       b.team_name,
       t.organization,
       b.business_sp,
       b.business_pct,
       b.technical_sp,
       b.technical_pct,
       b.total_sp,
       b.completed_sp,
       b.remain_sp,
       b.refined_sp,
       b.pending_refinement_sp,
       b.avg_velocity,
       b.tech_debt_sp,
       b.sprints_required,
       b.source_file,
       b.source_sheet,
       b.source_row
FROM backlog_snapshot b
LEFT JOIN team t ON t.team_key = b.team_key;

DROP VIEW IF EXISTS v_cxo_copilot_cost;
CREATE VIEW v_cxo_copilot_cost AS
SELECT w.edition,
       'sprint' AS grain,
       c.breakdown,
       c.sprint_name,
       c.team_group,
       c.organization,
       c.sku,
       c.currency,
       c.gross_usd,
       c.net_usd,
       c.discount_usd,
       c.quantity,
       c.source_file,
       c.source_sheet,
       c.source_row
FROM copilot_cost c
JOIN (
    SELECT DISTINCT sprint_name, start_date, end_date
    FROM sprint
    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
) sp ON sp.sprint_name = c.sprint_name
JOIN v_week_window w
  ON sp.start_date <= w.week_end
 AND sp.end_date >= w.week_start
WHERE c.breakdown = 'team_sprint';

-- =========================================================================
-- PRODUCT MANAGER VIEWS
-- =========================================================================

DROP VIEW IF EXISTS v_product_manager_features_vs_target;
CREATE VIEW v_product_manager_features_vs_target AS
SELECT w.edition,
       'item_target_date' AS grain,
       wi.id AS work_item_id,
       wi.team_name,
       wi.issue_type,
       wi.title,
       wi.sp,
       wi.status,
       wi.status_group,
       wi.release,
       wi.value_area,
       wi.target_date,
       wi.completed_date,
       wi.source_file,
       wi.source_sheet,
       wi.source_row
FROM work_item wi
JOIN v_week_window w
  ON wi.issue_type IN ('Feature', 'User Story')
 AND date(wi.target_date) BETWEEN w.week_start AND w.week_end;

DROP VIEW IF EXISTS v_product_manager_releases;
CREATE VIEW v_product_manager_releases AS
SELECT 'Current' AS edition,
       'snapshot' AS grain,
       wi.release,
       wi.team_name,
       wi.status_group,
       wi.id AS work_item_id,
       wi.issue_type,
       wi.title,
       wi.sp,
       wi.target_date,
       wi.source_file,
       wi.source_sheet,
       wi.source_row
FROM work_item wi
WHERE wi.release IS NOT NULL;

DROP VIEW IF EXISTS v_product_manager_backlog_health;
CREATE VIEW v_product_manager_backlog_health AS
SELECT 'Current' AS edition,
       'snapshot' AS grain,
       b.team_name,
       b.total_sp,
       b.remain_sp,
       b.refined_sp,
       b.pending_refinement_sp,
       b.tech_debt_sp,
       b.business_pct,
       b.technical_pct,
       b.avg_velocity,
       b.sprints_required,
       b.source_file,
       b.source_sheet,
       b.source_row
FROM backlog_snapshot b;

DROP VIEW IF EXISTS v_product_manager_dependencies;
CREATE VIEW v_product_manager_dependencies AS
SELECT 'Current' AS edition,
       'snapshot' AS grain,
       d.work_item_id,
       w1.team_name,
       w1.title AS work_item_title,
       w1.status_group AS work_item_status_group,
       d.relation_type,
       d.related_work_item_id,
       w2.title AS related_title,
       w2.status_group AS related_status_group,
       d.related_missing_flag,
       d.source_file,
       d.source_sheet,
       d.source_row
FROM work_item_dependency d
LEFT JOIN work_item w1 ON w1.id = d.work_item_id
LEFT JOIN work_item w2 ON w2.id = d.related_work_item_id;

DROP VIEW IF EXISTS v_product_manager_due_next_week;
CREATE VIEW v_product_manager_due_next_week AS
SELECT w.edition,
       'planned_target_date' AS grain,
       wi.id AS work_item_id,
       wi.team_name,
       wi.issue_type,
       wi.title,
       wi.sp,
       wi.status,
       wi.status_group,
       wi.release,
       wi.current_sprint,
       wi.target_date,
       wi.source_file,
       wi.source_sheet,
       wi.source_row
FROM work_item wi
JOIN v_week_window w
  ON w.edition = 'Next'
 AND wi.status_group IN ('in_progress', 'not_started')
 AND date(wi.target_date) BETWEEN w.week_start AND w.week_end;

-- =========================================================================
-- AGILE TEAM VIEWS (filtered to settings.agile_team_default, e.g. MosaicHub)
-- =========================================================================

DROP VIEW IF EXISTS v_agile_team_work_items;
CREATE VIEW v_agile_team_work_items AS
SELECT w.edition,
       'daily_or_open' AS grain,
       wi.id AS work_item_id,
       wi.team_name,
       wi.current_sprint,
       wi.issue_type,
       wi.title,
       wi.sp,
       wi.status,
       wi.status_group,
       wi.completed_date,
       wi.target_date,
       wi.source_file,
       wi.source_sheet,
       wi.source_row
FROM work_item wi
JOIN settings s ON s.key = 'agile_team_default'
JOIN v_week_window w
  ON lower(wi.team_name) = lower(s.value)
 AND (
     (w.edition IN ('Past', 'Current') AND wi.status_group = 'done' AND date(wi.completed_date) BETWEEN w.week_start AND w.week_end)
     OR (w.edition = 'Current' AND wi.status_group IN ('in_progress', 'not_started'))
     OR (w.edition = 'Next' AND wi.status_group IN ('in_progress', 'not_started') AND date(wi.target_date) BETWEEN w.week_start AND w.week_end)
 );

DROP VIEW IF EXISTS v_agile_team_burndown;
CREATE VIEW v_agile_team_burndown AS
SELECT w.edition,
       'daily' AS grain,
       b.team_name,
       b.sprint_name,
       b.day_date,
       b.sp_remaining,
       b.hours_remaining,
       b.source_file,
       b.source_sheet,
       b.source_row
FROM burndown b
JOIN settings s ON s.key = 'agile_team_default'
JOIN v_week_window w
  ON lower(b.team_name) = lower(s.value)
 AND b.day_date BETWEEN w.week_start AND w.week_end;

DROP VIEW IF EXISTS v_agile_team_capacity;
CREATE VIEW v_agile_team_capacity AS
SELECT w.edition,
       'sprint' AS grain,
       c.team_name,
       c.sprint_name,
       c.person_name,
       c.activity,
       c.capacity_per_day,
       c.daily_total_for_person,
       c.exceeds_8h_flag,
       c.source_file,
       c.source_sheet,
       c.source_row
FROM capacity c
JOIN settings s ON s.key = 'agile_team_default'
JOIN (
    SELECT DISTINCT sprint_name, start_date, end_date
    FROM sprint
    WHERE start_date IS NOT NULL AND end_date IS NOT NULL
) sp ON sp.sprint_name = c.sprint_name
JOIN v_week_window w
  ON lower(c.team_name) = lower(s.value)
 AND sp.start_date <= w.week_end
 AND sp.end_date >= w.week_start;

DROP VIEW IF EXISTS v_agile_team_prs;
CREATE VIEW v_agile_team_prs AS
SELECT w.edition,
       'pr_event_daily' AS grain,
       p.team_name,
       p.repo,
       p.pr_number,
       p.title,
       p.state,
       p.is_merged,
       p.created_at,
       p.merged_at,
       p.cycle_time_hrs,
       p.changed_lines,
       p.human_reviewer_count,
       p.source_file,
       p.source_sheet,
       p.source_row
FROM pull_request p
JOIN settings s ON s.key = 'agile_team_default'
JOIN v_week_window w
  ON lower(p.team_name) = lower(s.value)
 AND (
     (p.is_merged = 1 AND date(p.merged_at) BETWEEN w.week_start AND w.week_end)
     OR (date(p.created_at) BETWEEN w.week_start AND w.week_end)
     OR (p.state = 'open' AND w.edition IN ('Current', 'Next'))
 );

DROP VIEW IF EXISTS v_agile_team_copilot_usage;
CREATE VIEW v_agile_team_copilot_usage AS
SELECT w.edition,
       'daily' AS grain,
       d.day_date,
       tr.team_name,
       d.repo,
       d.branch,
       d.tokens,
       d.interactions,
       d.lines_added,
       d.lines_deleted,
       d.source_file,
       d.source_sheet,
       d.source_row
FROM copilot_developer_day d
JOIN team_repo tr ON tr.repo = d.repo
JOIN settings s ON s.key = 'agile_team_default'
JOIN v_week_window w
  ON lower(tr.team_name) = lower(s.value)
 AND d.day_date BETWEEN w.week_start AND w.week_end;
