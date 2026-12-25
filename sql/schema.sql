-- Shared SQLite data layer schema for "Innovative Newspaper by Role"
-- Rebuilt cleanly by `python -m pipeline.build`

PRAGMA foreign_keys = OFF;

-- =========================================================================
-- Configuration & Reference Tables
-- =========================================================================

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS team (
    team_key TEXT PRIMARY KEY,          -- lowercased trimmed team name
    team_name TEXT NOT NULL,            -- canonical display name
    project TEXT,
    organization TEXT NOT NULL DEFAULT 'Unknown',
    in_team_org_map INTEGER NOT NULL DEFAULT 0,
    source_file TEXT,
    source_sheet TEXT,
    source_row INTEGER
);

CREATE TABLE IF NOT EXISTS sprint (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alm TEXT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT NOT NULL,          -- normalized e.g. 'Sprint 23'
    raw_sprint_name TEXT,               -- original e.g. 'Prodify\Sprint 23'
    start_date TEXT,                    -- YYYY-MM-DD
    end_date TEXT,                      -- YYYY-MM-DD
    is_current INTEGER NOT NULL DEFAULT 0,
    source_file TEXT,
    source_sheet TEXT,
    source_row INTEGER
);

CREATE TABLE IF NOT EXISTS role (
    role_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description TEXT,
    source_file TEXT,
    source_sheet TEXT,
    source_row INTEGER
);

CREATE TABLE IF NOT EXISTS persona_metric (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section TEXT,
    metric TEXT,
    definition TEXT,
    source TEXT,
    status TEXT,
    cxo TEXT,
    business_leader TEXT,
    product_manager TEXT,
    product_owner TEXT,
    devops TEXT,
    scrum_master TEXT,
    program_manager TEXT,
    agile_team TEXT,
    rationale TEXT,
    source_file TEXT,
    source_sheet TEXT,
    source_row INTEGER
);

CREATE TABLE IF NOT EXISTS team_repo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_name TEXT NOT NULL,
    team_key TEXT,
    repo TEXT NOT NULL,                 -- org-stripped repo name
    source_file TEXT,
    source_sheet TEXT,
    source_row INTEGER
);

-- =========================================================================
-- Work Items & Dependencies
-- =========================================================================

CREATE TABLE IF NOT EXISTS work_item (
    id INTEGER PRIMARY KEY,
    team_name TEXT,
    team_key TEXT,
    original_sprint TEXT,
    current_sprint TEXT,
    issue_type TEXT,
    assignee TEXT,
    title TEXT,
    sp REAL,
    status TEXT,
    status_group TEXT,                  -- done | in_progress | not_started | removed
    created_date TEXT,                  -- ISO 8601 UTC or YYYY-MM-DD
    activated_date TEXT,
    state_changed_date TEXT,
    completed_date TEXT,
    target_date TEXT,
    parent_id INTEGER,
    parent_missing_flag INTEGER NOT NULL DEFAULT 0,
    area TEXT,
    value_area TEXT,
    release TEXT,
    severity TEXT,
    description_present TEXT,
    acceptance_criteria_present TEXT,
    child_work_items_present TEXT,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS work_item_dependency (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_item_id INTEGER NOT NULL,
    related_work_item_id INTEGER NOT NULL,
    relation_type TEXT NOT NULL,        -- predecessor | successor
    related_missing_flag INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (work_item_id) REFERENCES work_item(id)
);

-- =========================================================================
-- Sprint Metrics, Stability, Burndown, Capacity & Adherence
-- =========================================================================

CREATE TABLE IF NOT EXISTS committed_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alm TEXT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    committed_points REAL,
    completed_points REAL,
    capacity_points REAL,
    has_data INTEGER NOT NULL DEFAULT 1,
    work_item_done_sp REAL,
    disagrees_with_work_items_flag INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS sprint_stability (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alm TEXT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    day1_committed_sp REAL,
    abs_delta_sp REAL,
    stability_pct REAL,
    has_data INTEGER NOT NULL DEFAULT 1,
    events_abs_delta_sp REAL,
    disagrees_with_events_flag INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS stability_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alm TEXT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    day_index INTEGER,
    event_date TEXT,                    -- YYYY-MM-DD
    event_type TEXT,
    item_id INTEGER,
    item_type TEXT,
    title TEXT,
    old_sp REAL,
    new_sp REAL,
    abs_delta_sp REAL,
    change_pct REAL,
    changed_by TEXT,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS burndown (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alm TEXT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    day_date TEXT,                      -- YYYY-MM-DD
    sp_remaining REAL,
    hours_remaining REAL,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS capacity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT,
    board_team_path TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    person_name TEXT,
    activity TEXT,
    capacity_per_day REAL,
    daily_total_for_person REAL,
    exceeds_8h_flag INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS day_off (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    person_name TEXT,                   -- NULL for team holidays (_TEAM_DAYS_OFF)
    scope TEXT NOT NULL,                -- team | person
    start_date TEXT,                    -- YYYY-MM-DD
    end_date TEXT,                      -- YYYY-MM-DD
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS process_adherence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alm TEXT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    parameter TEXT,
    violation_count INTEGER,
    total_applicable INTEGER,
    violation_pct REAL,                 -- NULL when total_applicable = 0
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS adherence_violation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    adherence_id INTEGER NOT NULL,
    team_name TEXT,
    team_key TEXT,
    sprint_name TEXT,
    parameter TEXT,
    work_item_id INTEGER,
    item_title TEXT,
    raw_json TEXT,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (adherence_id) REFERENCES process_adherence(id)
);

-- =========================================================================
-- Flow & Snapshots
-- =========================================================================

CREATE TABLE IF NOT EXISTS flow (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_item_id INTEGER,
    title TEXT,
    issue_type TEXT,
    team_name TEXT,                     -- taken from work_item when matched
    team_key TEXT,
    source_team TEXT,                   -- original team in Flow sheet
    assignee TEXT,
    current_state TEXT,
    sprint_name TEXT,
    new_hrs REAL,
    refined_hrs REAL,
    active_hrs REAL,
    resolved_hrs REAL,
    reopened_hrs REAL,
    testing_hrs REAL,
    closed_hrs REAL,
    total_cycle_time_hrs REAL,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (work_item_id) REFERENCES work_item(id)
);

CREATE TABLE IF NOT EXISTS flow_state_interval (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    flow_id INTEGER NOT NULL,
    work_item_id INTEGER,
    sprint_name TEXT,
    state TEXT,
    entered_at TEXT,                    -- ISO 8601 UTC (source has no TZ, assumed UTC)
    exited_at TEXT,
    duration_hrs REAL,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (flow_id) REFERENCES flow(id)
);

CREATE TABLE IF NOT EXISTS backlog_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT,
    team_name TEXT,
    team_key TEXT,
    business_sp REAL,
    business_pct REAL,
    technical_sp REAL,
    technical_pct REAL,
    total_sp REAL,
    completed_sp REAL,
    remain_sp REAL,
    refined_sp REAL,
    pending_refinement_sp REAL,
    avg_velocity REAL,
    avg_size REAL,
    tech_debt_sp REAL,
    sprints_required REAL,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS delivery_performance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset TEXT,
    team_name TEXT,
    team_key TEXT,
    project TEXT,
    metric_x REAL,
    metric_y REAL,
    label_x TEXT,
    label_y TEXT,
    meta_sprints_used TEXT,             -- recorded from _meta row
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

-- =========================================================================
-- GitHub Pull Requests & Commits
-- =========================================================================

CREATE TABLE IF NOT EXISTS pull_request (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_name TEXT,
    team_key TEXT,
    repo TEXT,
    pr_number INTEGER,
    title TEXT,
    state TEXT,
    is_merged INTEGER NOT NULL DEFAULT 0,
    base_branch TEXT,
    source_branch TEXT,
    created_at TEXT,                    -- ISO 8601 UTC
    review_requested_at TEXT,
    first_review_at TEXT,
    approval_at TEXT,
    merged_at TEXT,
    cycle_time_hrs REAL,
    pickup_time_hrs REAL,
    human_pickup_time_hrs REAL,
    review_time_hrs REAL,
    additions INTEGER,
    deletions INTEGER,
    changed_lines INTEGER,
    size TEXT,
    review_comments INTEGER,
    reviewer_count INTEGER,
    human_reviewer_count INTEGER,
    total_commits INTEGER,
    rework_commits INTEGER,
    rework_rate REAL,
    author_type TEXT,
    author TEXT,
    author_matched_flag INTEGER NOT NULL DEFAULT 0,
    merged_by TEXT,                     -- NULL if empty
    flag_large_pr INTEGER NOT NULL DEFAULT 0,
    flag_self_merged INTEGER NOT NULL DEFAULT 0,
    flag_merged_no_approval INTEGER NOT NULL DEFAULT 0,
    flag_created_before_window INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (team_key) REFERENCES team(team_key)
);

CREATE TABLE IF NOT EXISTS pr_reviewer (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pull_request_id INTEGER NOT NULL,
    reviewer_login TEXT NOT NULL,
    is_bot INTEGER NOT NULL DEFAULT 0,
    matched_person_flag INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (pull_request_id) REFERENCES pull_request(id)
);

CREATE TABLE IF NOT EXISTS pr_work_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pull_request_id INTEGER NOT NULL,
    work_item_id INTEGER NOT NULL,
    work_item_missing_flag INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL,
    FOREIGN KEY (pull_request_id) REFERENCES pull_request(id)
);

CREATE TABLE IF NOT EXISTS commit_sprint_repo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sprint_name TEXT NOT NULL,
    start_date TEXT,
    end_date TEXT,
    org TEXT,
    repo TEXT NOT NULL,                 -- org-stripped repo name
    raw_repo TEXT,
    commits INTEGER,
    additions INTEGER,
    deletions INTEGER,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS commit_sprint_author (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sprint_name TEXT NOT NULL,
    start_date TEXT,
    end_date TEXT,
    author TEXT NOT NULL,
    author_matched_flag INTEGER NOT NULL DEFAULT 0,
    commits INTEGER,
    additions INTEGER,
    deletions INTEGER,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS merged_pr_activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sprint_name TEXT NOT NULL,
    day_date TEXT,                      -- YYYY-MM-DD
    repo TEXT NOT NULL,                 -- org-stripped repo name
    raw_repo TEXT,
    pr_number INTEGER,
    title TEXT,
    author TEXT,
    author_matched_flag INTEGER NOT NULL DEFAULT 0,
    additions INTEGER,
    deletions INTEGER,
    is_outlier_gt_500k INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

-- =========================================================================
-- GitHub Copilot Usage & Cost
-- =========================================================================

CREATE TABLE IF NOT EXISTS copilot_contribution_sprint (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sprint_name TEXT NOT NULL,
    start_date TEXT,
    end_date TEXT,
    lines_added_total INTEGER,
    lines_added_by_copilot INTEGER,
    copilot_contribution_pct REAL,
    outlier_lines_excluded INTEGER NOT NULL DEFAULT 0,
    adjusted_lines_added_total INTEGER,
    adjusted_copilot_contribution_pct REAL,
    adjustment_note TEXT,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_model_sprint (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sprint_name TEXT NOT NULL,
    model TEXT NOT NULL,
    code_generations INTEGER,
    interactions INTEGER,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_model_day (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day_date TEXT NOT NULL,             -- YYYY-MM-DD
    sprint_name TEXT,
    model TEXT NOT NULL,
    code_generations INTEGER,
    interactions INTEGER,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_developer_day (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day_date TEXT,                      -- YYYY-MM-DD
    developer TEXT,
    developer_matched_flag INTEGER NOT NULL DEFAULT 0,
    tokens INTEGER,
    interactions INTEGER,
    lines_added INTEGER,
    lines_deleted INTEGER,
    repo TEXT,
    branch TEXT,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_cost (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    breakdown TEXT NOT NULL,            -- date | team_date | sprint | sprint_sku | team_sprint | org_sprint
    day_date TEXT,                      -- YYYY-MM-DD (for date, team_date)
    sprint_name TEXT,                   -- normalized (for sprint, sprint_sku, team_sprint, org_sprint)
    team_group TEXT,                    -- raw team group e.g. 'InsightHub, QuickLedger', 'MosaicHub', '(unmapped)'
    sku TEXT,                           -- for sprint_sku
    organization TEXT,                  -- for org_sprint
    currency TEXT NOT NULL DEFAULT 'USD',
    gross_usd REAL,
    net_usd REAL,
    discount_usd REAL,
    quantity REAL,
    source_file TEXT NOT NULL,
    source_sheet TEXT NOT NULL,
    source_row INTEGER NOT NULL
);

-- =========================================================================
-- Operational Metadata
-- =========================================================================

CREATE TABLE IF NOT EXISTS source_freshness (
    dataset TEXT PRIMARY KEY,
    grain TEXT NOT NULL,                -- daily | sprint | snapshot
    earliest_date TEXT,
    latest_date TEXT,
    row_count INTEGER NOT NULL DEFAULT 0,
    is_future_planned INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    source_file TEXT
);

CREATE TABLE IF NOT EXISTS load_issue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    severity TEXT NOT NULL,             -- info | warning | error
    rule TEXT NOT NULL,
    source_file TEXT,
    source_sheet TEXT,
    source_row INTEGER,
    entity_id TEXT,
    message TEXT NOT NULL
);

-- =========================================================================
-- Indexes (team, sprint, date, breakdown)
-- =========================================================================

CREATE INDEX IF NOT EXISTS idx_sprint_name ON sprint(sprint_name);
CREATE INDEX IF NOT EXISTS idx_sprint_team ON sprint(team_key);
CREATE INDEX IF NOT EXISTS idx_team_repo_team ON team_repo(team_key);
CREATE INDEX IF NOT EXISTS idx_team_repo_repo ON team_repo(repo);

CREATE INDEX IF NOT EXISTS idx_wi_team ON work_item(team_key);
CREATE INDEX IF NOT EXISTS idx_wi_current_sprint ON work_item(current_sprint);
CREATE INDEX IF NOT EXISTS idx_wi_completed_date ON work_item(completed_date);
CREATE INDEX IF NOT EXISTS idx_wi_target_date ON work_item(target_date);
CREATE INDEX IF NOT EXISTS idx_wi_status_group ON work_item(status_group);
CREATE INDEX IF NOT EXISTS idx_wid_item ON work_item_dependency(work_item_id);
CREATE INDEX IF NOT EXISTS idx_wid_related ON work_item_dependency(related_work_item_id);

CREATE INDEX IF NOT EXISTS idx_cp_team_sprint ON committed_points(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_ss_team_sprint ON sprint_stability(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_se_team_sprint ON stability_event(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_se_date ON stability_event(event_date);
CREATE INDEX IF NOT EXISTS idx_bd_team_sprint ON burndown(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_bd_date ON burndown(day_date);
CREATE INDEX IF NOT EXISTS idx_cap_team_sprint ON capacity(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_do_team_sprint ON day_off(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_pa_team_sprint ON process_adherence(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_av_adherence ON adherence_violation(adherence_id);

CREATE INDEX IF NOT EXISTS idx_flow_wi ON flow(work_item_id);
CREATE INDEX IF NOT EXISTS idx_flow_team_sprint ON flow(team_key, sprint_name);
CREATE INDEX IF NOT EXISTS idx_fsi_flow ON flow_state_interval(flow_id);
CREATE INDEX IF NOT EXISTS idx_fsi_wi ON flow_state_interval(work_item_id);

CREATE INDEX IF NOT EXISTS idx_backlog_team ON backlog_snapshot(team_key);
CREATE INDEX IF NOT EXISTS idx_dp_team ON delivery_performance(team_key);

CREATE INDEX IF NOT EXISTS idx_pr_team ON pull_request(team_key);
CREATE INDEX IF NOT EXISTS idx_pr_created ON pull_request(created_at);
CREATE INDEX IF NOT EXISTS idx_pr_merged ON pull_request(merged_at);
CREATE INDEX IF NOT EXISTS idx_pr_repo ON pull_request(repo);
CREATE INDEX IF NOT EXISTS idx_prr_pr ON pr_reviewer(pull_request_id);
CREATE INDEX IF NOT EXISTS idx_prwi_pr ON pr_work_item(pull_request_id);
CREATE INDEX IF NOT EXISTS idx_prwi_wi ON pr_work_item(work_item_id);

CREATE INDEX IF NOT EXISTS idx_csr_sprint ON commit_sprint_repo(sprint_name);
CREATE INDEX IF NOT EXISTS idx_csr_repo ON commit_sprint_repo(repo);
CREATE INDEX IF NOT EXISTS idx_csa_sprint ON commit_sprint_author(sprint_name);
CREATE INDEX IF NOT EXISTS idx_mpa_sprint ON merged_pr_activity(sprint_name);
CREATE INDEX IF NOT EXISTS idx_mpa_date ON merged_pr_activity(day_date);

CREATE INDEX IF NOT EXISTS idx_ccs_sprint ON copilot_contribution_sprint(sprint_name);
CREATE INDEX IF NOT EXISTS idx_cms_sprint ON copilot_model_sprint(sprint_name);
CREATE INDEX IF NOT EXISTS idx_cmd_date ON copilot_model_day(day_date);
CREATE INDEX IF NOT EXISTS idx_cmd_sprint ON copilot_model_day(sprint_name);
CREATE INDEX IF NOT EXISTS idx_cdd_date ON copilot_developer_day(day_date);
CREATE INDEX IF NOT EXISTS idx_cc_breakdown_sprint ON copilot_cost(breakdown, sprint_name);
CREATE INDEX IF NOT EXISTS idx_cc_breakdown_date ON copilot_cost(breakdown, day_date);

CREATE INDEX IF NOT EXISTS idx_load_issue_rule ON load_issue(rule);
