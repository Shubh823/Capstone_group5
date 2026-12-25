# Validation Report

Generated automatically by `python -m pipeline.build`. No personal records or names are printed.

## 1. Source Load Summary

| Source | Rows Read | Rows Loaded | Rows Skipped |
|---|---:|---:|---:|
| Project_data.xlsx / Team-Org Map | 35 | 35 | 0 |
| Project_data.xlsx / Sprint Dates | 130 | 130 | 0 |
| Project_data.xlsx / Role_Definitions | 13 | 13 | 0 |
| Project_data.xlsx / Persona-Metrics | 180 | 180 | 0 |
| Project_data.xlsx / Project Data | 1670 | 1670 | 0 |
| Project_data.xlsx / Capacity_Prodify_Sprint 22-25 | 593 | 460 | 133 |
| Project_data.xlsx / Committed_Points | 101 | 101 | 0 |
| Project_data.xlsx / Sprint_Stability_Events | 233 | 233 | 0 |
| Project_data.xlsx / Sprint_Stability | 101 | 101 | 0 |
| Project_data.xlsx / Burndown_Data | 572 | 572 | 0 |
| Project_data.xlsx / Process Adherence | 970 | 970 | 0 |
| Project_data.xlsx / Flow_Prodify_Sprint 22-24 | 1070 | 1070 | 0 |
| Project_data.xlsx / Backlog Data | 38 | 38 | 0 |
| Project_data.xlsx / Delivery_Performance | 157 | 156 | 1 |
| Project_data.xlsx / Tokens_Copilot | 1239 | 1239 | 0 |
| github_pull_requests.json / prs | 99 | 99 | 0 |
| github_commits_by_sprint.json / by_repo | 35 | 35 | 0 |
| github_commits_by_sprint.json / by_author | 53 | 53 | 0 |
| github_commits_by_sprint.json / merged_pr_activity | 185 | 185 | 0 |
| copilot_usage.json / models_by_day | 267 | 267 | 0 |
| copilot_cost.json / all 6 breakdowns | 177 | 177 | 0 |

## 2. Database Table Row Counts

| Table | Row Count |
|---|---:|
| `adherence_violation` | 2899 |
| `backlog_snapshot` | 38 |
| `burndown` | 572 |
| `capacity` | 460 |
| `commit_sprint_author` | 53 |
| `commit_sprint_repo` | 35 |
| `committed_points` | 101 |
| `copilot_contribution_sprint` | 3 |
| `copilot_cost` | 177 |
| `copilot_developer_day` | 1239 |
| `copilot_model_day` | 267 |
| `copilot_model_sprint` | 48 |
| `day_off` | 96 |
| `delivery_performance` | 156 |
| `flow` | 1070 |
| `flow_state_interval` | 2611 |
| `load_issue` | 956 |
| `merged_pr_activity` | 185 |
| `persona_metric` | 180 |
| `pr_reviewer` | 243 |
| `pr_work_item` | 7 |
| `process_adherence` | 970 |
| `pull_request` | 99 |
| `role` | 13 |
| `settings` | 8 |
| `source_freshness` | 14 |
| `sprint` | 130 |
| `sprint_stability` | 101 |
| `stability_event` | 233 |
| `team` | 46 |
| `team_repo` | 7 |
| `work_item` | 1670 |
| `work_item_dependency` | 40 |

## 3. Load Issues by Rule

Total issues flagged: **956**

| Severity | Rule | Count |
|---|---|---:|
| info | `unmatched_login_copilot_dev` | 656 |
| warning | `work_item_missing_parent` | 207 |
| warning | `pr_large_over_5000_lines` | 24 |
| warning | `pr_self_merged` | 18 |
| info | `unmatched_login_commit_author` | 13 |
| warning | `stability_total_vs_events_mismatch` | 13 |
| warning | `team_missing_from_org_map` | 11 |
| warning | `committed_points_vs_work_items_mismatch` | 6 |
| warning | `pr_merged_without_approval` | 3 |
| info | `pr_created_before_window` | 2 |
| warning | `capacity_exceeds_8h` | 2 |
| warning | `merged_pr_outlier_gt_500k` | 1 |
