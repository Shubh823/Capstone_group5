# Data Dictionary — `data/newspaper.db`

Every fact table carries three lineage columns:
- `source_file`: source filename inside `data/`
- `source_sheet`: Excel sheet name or JSON path
- `source_row`: 1-based Excel row number or 0-based JSON array/object index

## Reference & Configuration Tables

| Table | Source | Key Columns |
|---|---|---|
| `settings` | `config/settings.yaml`, `config/roles.yaml` | `key` (PK), `value`, `description` |
| `team` | `Team-Org Map` (+ teams discovered in facts) | `team_key` (PK), `team_name`, `project`, `organization` (`'Unknown'` if absent), `in_team_org_map` |
| `sprint` | `Sprint Dates` | `id` (PK), `alm`, `project`, `team_name`, `team_key`, `sprint_name` (normalized), `raw_sprint_name`, `start_date`, `end_date`, `is_current` |
| `role` | `Role_Definitions` | `role_id` (PK), `display_name`, `description` |
| `persona_metric` | `Persona-Metrics` | `id` (PK), `section`, `metric`, `definition`, `source`, `status`, 8 role flags, `rationale` |
| `team_repo` | `github_commits_by_sprint.json` (`team_repos`) | `id` (PK), `team_name`, `team_key`, `repo` (org-stripped) |

## Work Items & Dependencies

| Table | Source | Key Columns |
|---|---|---|
| `work_item` | `Project Data` | `id` (PK), `team_name`, `team_key`, `original_sprint`, `current_sprint`, `issue_type`, `assignee`, `title`, `sp` (`NULL` if empty), `status`, `status_group`, `created_date`, `activated_date`, `state_changed_date`, `completed_date`, `target_date`, `parent_id`, `parent_missing_flag`, `area`, `value_area`, `release`, `severity`, `description_present`, `acceptance_criteria_present`, `child_work_items_present` |
| `work_item_dependency` | `Project Data` (`Predecessor`, `Successor`) | `id` (PK), `work_item_id`, `related_work_item_id`, `relation_type` (`predecessor`/`successor`), `related_missing_flag` |

## Sprint Metrics, Capacity & Process Adherence

| Table | Source | Key Columns |
|---|---|---|
| `committed_points` | `Committed_Points` | `id` (PK), `team_name`, `sprint_name`, `committed_points`, `completed_points`, `capacity_points`, `has_data`, `work_item_done_sp`, `disagrees_with_work_items_flag` |
| `sprint_stability` | `Sprint_Stability` | `id` (PK), `team_name`, `sprint_name`, `day1_committed_sp`, `abs_delta_sp`, `stability_pct`, `has_data`, `events_abs_delta_sp`, `disagrees_with_events_flag` |
| `stability_event` | `Sprint_Stability_Events` | `id` (PK), `team_name`, `sprint_name`, `day_index`, `event_date`, `event_type`, `item_id`, `item_type`, `title`, `old_sp`, `new_sp`, `abs_delta_sp`, `change_pct`, `changed_by` |
| `burndown` | `Burndown_Data` | `id` (PK), `team_name`, `sprint_name`, `day_date`, `sp_remaining`, `hours_remaining` |
| `capacity` | `Capacity_Prodify_Sprint 22–25` | `id` (PK), `team_name`, `sprint_name`, `person_name`, `activity`, `capacity_per_day`, `daily_total_for_person`, `exceeds_8h_flag` |
| `day_off` | `Capacity_Prodify_Sprint 22–25` (`Days Off` JSON, `_TEAM_DAYS_OFF`) | `id` (PK), `team_name`, `sprint_name`, `person_name` (`NULL` for team holidays), `scope` (`team`/`person`), `start_date`, `end_date` |
| `process_adherence` | `Process Adherence` | `id` (PK), `team_name`, `sprint_name`, `parameter`, `violation_count`, `total_applicable`, `violation_pct` (`NULL` when `total_applicable = 0`) |
| `adherence_violation` | `Process Adherence` (`Violating Items JSON`) | `id` (PK), `adherence_id`, `team_name`, `sprint_name`, `parameter`, `work_item_id`, `item_title`, `raw_json` |

## Flow & Snapshots

| Table | Source | Key Columns |
|---|---|---|
| `flow` | `Flow_Prodify_Sprint 22–24` | `id` (PK), `work_item_id`, `team_name` (from `work_item`), `source_team`, `sprint_name`, `current_state`, per-state `*_hrs`, `total_cycle_time_hrs` |
| `flow_state_interval` | `Flow_Prodify_Sprint 22–24` (`State_Dates_JSON`) | `id` (PK), `flow_id`, `work_item_id`, `sprint_name`, `state`, `entered_at` (UTC assumed), `exited_at` (UTC assumed), `duration_hrs` |
| `backlog_snapshot` | `Backlog Data` | `id` (PK), `team_name`, `business_sp`, `business_pct`, `technical_sp`, `technical_pct`, `total_sp`, `completed_sp`, `remain_sp`, `refined_sp`, `pending_refinement_sp`, `avg_velocity`, `avg_size`, `tech_debt_sp`, `sprints_required` |
| `delivery_performance` | `Delivery_Performance` (`_meta` skipped, recorded) | `id` (PK), `dataset`, `team_name`, `project`, `metric_x`, `metric_y`, `label_x`, `label_y`, `meta_sprints_used` |

## GitHub Pull Requests & Commits

| Table | Source | Key Columns |
|---|---|---|
| `pull_request` | `github_pull_requests.json` (`prs`) | `id` (PK), `team_name`, `repo`, `pr_number`, `title`, `state`, `is_merged`, `created_at`, `merged_at`, `cycle_time_hrs`, `pickup_time_hrs`, `human_pickup_time_hrs`, `review_time_hrs`, `additions`, `deletions`, `changed_lines`, `reviewer_count`, `human_reviewer_count`, `author`, `author_matched_flag`, `merged_by`, `flag_large_pr`, `flag_self_merged`, `flag_merged_no_approval`, `flag_created_before_window` |
| `pr_reviewer` | `github_pull_requests.json` (`prs[].reviewers`) | `id` (PK), `pull_request_id`, `reviewer_login`, `is_bot`, `matched_person_flag` |
| `pr_work_item` | `github_pull_requests.json` (`prs[].work_item_ids`) | `id` (PK), `pull_request_id`, `work_item_id`, `work_item_missing_flag` |
| `commit_sprint_repo` | `github_commits_by_sprint.json` (`sprints[].by_repo`) | `id` (PK), `sprint_name`, `start_date`, `end_date`, `org`, `repo` (org-stripped), `raw_repo`, `commits`, `additions`, `deletions` |
| `commit_sprint_author` | `github_commits_by_sprint.json` (`sprints[].by_author`) | `id` (PK), `sprint_name`, `author`, `author_matched_flag`, `commits`, `additions`, `deletions` |
| `merged_pr_activity` | `github_commits_by_sprint.json` (`sprints[].merged_pr_activity`) | `id` (PK), `sprint_name`, `day_date`, `repo` (org-stripped), `pr_number`, `title`, `author`, `additions`, `deletions`, `is_outlier_gt_500k` |

## GitHub Copilot Usage & Cost

| Table | Source | Key Columns |
|---|---|---|
| `copilot_contribution_sprint` | `copilot_usage.json` (`copilot_code_contribution_by_sprint`) | `id` (PK), `sprint_name`, `lines_added_total`, `lines_added_by_copilot`, `copilot_contribution_pct`, `outlier_lines_excluded`, `adjusted_lines_added_total`, `adjusted_copilot_contribution_pct`, `adjustment_note` |
| `copilot_model_sprint` | `copilot_usage.json` (`models_by_sprint`) | `id` (PK), `sprint_name`, `model`, `code_generations`, `interactions` |
| `copilot_model_day` | `copilot_usage.json` (`models_by_day`) | `id` (PK), `day_date`, `sprint_name`, `model`, `code_generations`, `interactions` |
| `copilot_developer_day` | `Tokens_Copilot` | `id` (PK), `day_date`, `developer`, `developer_matched_flag`, `tokens`, `interactions`, `lines_added`, `lines_deleted`, `repo`, `branch` |
| `copilot_cost` | `copilot_cost.json` (6 breakdowns) | `id` (PK), `breakdown` (`date`/`team_date`/`sprint`/`sprint_sku`/`team_sprint`/`org_sprint`), `day_date`, `sprint_name`, `team_group`, `sku`, `organization`, `currency`, `gross_usd`, `net_usd`, `discount_usd`, `quantity` |

## Operational Metadata

| Table | Source | Key Columns |
|---|---|---|
| `source_freshness` | Computed at build time | `dataset` (PK), `grain`, `earliest_date`, `latest_date`, `row_count`, `is_future_planned`, `notes`, `source_file` |
| `load_issue` | Pipeline validation & cleaning | `id` (PK), `severity` (`info`/`warning`/`error`), `rule`, `source_file`, `source_sheet`, `source_row`, `entity_id`, `message` |
