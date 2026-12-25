"""Clean, normalize, expand JSON columns, compute flags, and build table records."""

from __future__ import annotations

import datetime as dt
import json
import math
import re
from collections import defaultdict
from typing import Any, Optional

import pandas as pd

from pipeline.validate import (
    CopilotCostModel,
    CopilotModelDayModel,
    IssueLog,
    PullRequestModel,
    WorkItemModel,
)


def _is_empty(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    return False


def clean_str(val: Any) -> Optional[str]:
    if _is_empty(val):
        return None
    s = str(val).strip()
    return s if s != "" else None


def to_float(val: Any) -> Optional[float]:
    if _is_empty(val):
        return None
    try:
        v = float(val)
        return None if math.isnan(v) or math.isinf(v) else v
    except (ValueError, TypeError):
        return None


def to_int(val: Any) -> Optional[int]:
    f = to_float(val)
    if f is None:
        return None
    return int(round(f))


def normalize_sprint(raw: Any) -> Optional[str]:
    """Normalise 'Prodify\\Sprint 23' and 'Sprint 23' to 'Sprint 23'."""
    s = clean_str(raw)
    if s is None:
        return None
    if "\\" in s:
        s = s.split("\\")[-1].strip()
    return s


def strip_repo_org(repo: Any) -> Optional[str]:
    """Strip organisation prefix from 'Org/repo-name' -> 'repo-name'."""
    s = clean_str(repo)
    if s is None:
        return None
    if "/" in s:
        return s.split("/")[-1].strip()
    return s


def team_key_of(team_name: Any) -> Optional[str]:
    s = clean_str(team_name)
    return s.lower() if s else None


def person_norm_key(name: Any) -> Optional[str]:
    """Lowercase and remove spaces, hyphens, and punctuation for login-to-name matching."""
    s = clean_str(name)
    if s is None:
        return None
    return re.sub(r"[^a-z0-9]", "", s.lower())


def parse_date_iso(val: Any) -> Optional[str]:
    """Parse Excel datetime/date or multiple string date formats into YYYY-MM-DD."""
    if _is_empty(val):
        return None
    if isinstance(val, (dt.datetime, pd.Timestamp)):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, dt.date):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        # Excel serial date fallback
        try:
            base = dt.datetime(1899, 12, 30)
            return (base + dt.timedelta(days=float(val))).strftime("%Y-%m-%d")
        except Exception:
            return None

    s = str(val).strip()
    # Direct ISO prefix
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)

    for fmt in (
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d-%b-%Y",
        "%d-%b-%y",
        "%Y/%m/%d",
        "%d %b %Y",
        "%b %d, %Y",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
    ):
        try:
            return dt.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_timestamp_utc(val: Any) -> Optional[str]:
    """Parse timestamp into ISO 8601 UTC string 'YYYY-MM-DDTHH:MM:SSZ'. Naive timestamps treated as UTC."""
    if _is_empty(val):
        return None
    if isinstance(val, (dt.datetime, pd.Timestamp)):
        if val.tzinfo is not None:
            val = val.astimezone(dt.timezone.utc)
        else:
            val = val.replace(tzinfo=dt.timezone.utc)
        return val.strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(val, dt.date):
        return f"{val.strftime('%Y-%m-%d')}T00:00:00Z"

    s = str(val).strip()
    # Handle ISO with Z or offset
    iso_candidate = s[:-1] + "+00:00" if s.endswith("Z") else s
    try:
        parsed = dt.datetime.fromisoformat(iso_candidate)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(dt.timezone.utc)
        else:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        pass

    d = parse_date_iso(s)
    if d:
        return f"{d}T00:00:00Z"
    return None


def _safe_json_loads(raw: Any) -> Any:
    if _is_empty(raw):
        return None
    if isinstance(raw, (list, dict)):
        return raw
    s = str(raw).strip()
    if not s:
        return None
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return None


def _parse_id_list(raw: Any) -> list[int]:
    """Parse comma/semicolon-separated work item IDs."""
    s = clean_str(raw)
    if not s:
        return []
    out: list[int] = []
    for part in re.split(r"[,;\s]+", s):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(int(float(part)))
        except ValueError:
            continue
    return out


def _status_group_map(settings: dict[str, Any]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for group_name, statuses in settings["status_groups"].items():
        for st in statuses:
            mapping[st.lower()] = group_name
    return mapping


def transform_all(raw: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    """Transform all raw Excel & JSON inputs into clean, validated table row lists."""
    issues = IssueLog()
    tables: dict[str, list[dict[str, Any]]] = defaultdict(list)
    source_stats: list[dict[str, Any]] = []

    excel_file = raw["excel_file"]
    sheets: dict[str, pd.DataFrame] = raw["excel_sheets"]
    status_map = _status_group_map(settings)
    thresholds = settings["thresholds"]
    pr_window_start = settings["dates"]["pr_window_start"]
    as_of_date = settings["dates"]["as_of_date"]

    # ------------------------------------------------------------------
    # 0. Settings
    # ------------------------------------------------------------------
    settings_rows = [
        ("as_of_date", str(as_of_date), "Reference date used dynamically by v_week_window (Monday-Sunday weeks)"),
        ("week_start", str(settings["dates"]["week_start"]), "First day of calendar week"),
        ("assumed_flow_timezone", str(settings["dates"]["assumed_flow_timezone"]), "Flow timestamps lack TZ; treated as UTC"),
        ("pr_window_start", str(pr_window_start), "PRs created before this date are kept and flagged"),
        ("pr_large_changed_lines", str(thresholds["pr_large_changed_lines"]), "Threshold for flagging large PRs"),
        ("pr_outlier_added_lines", str(thresholds["pr_outlier_added_lines"]), "Threshold for flagging outlier merged PRs affecting Copilot share"),
        ("daily_capacity_max_hrs", str(thresholds["daily_capacity_max_hrs"]), "Daily capacity hours per person above which a flag is raised"),
    ]
    for k, v, desc in settings_rows:
        tables["settings"].append({"key": k, "value": v, "description": desc})

    # ------------------------------------------------------------------
    # 1. Teams from Team-Org Map (canonical orgs)
    # ------------------------------------------------------------------
    teams_by_key: dict[str, dict[str, Any]] = {}

    def ensure_team(team_name: Optional[str], project: Optional[str] = None, src_file: Optional[str] = None, src_sheet: Optional[str] = None, src_row: Optional[int] = None) -> Optional[str]:
        tk = team_key_of(team_name)
        if not tk:
            return None
        if tk not in teams_by_key:
            teams_by_key[tk] = {
                "team_key": tk,
                "team_name": clean_str(team_name) or tk,
                "project": clean_str(project),
                "organization": "Unknown",
                "in_team_org_map": 0,
                "source_file": src_file,
                "source_sheet": src_sheet,
                "source_row": src_row,
            }
            if src_sheet != "Team-Org Map":
                issues.add(
                    "warning",
                    "team_missing_from_org_map",
                    f"Team '{teams_by_key[tk]['team_name']}' absent from Team-Org Map; organization set to 'Unknown'.",
                    src_file,
                    src_sheet,
                    src_row,
                    tk,
                )
        return tk

    df_org = sheets.get("Team-Org Map", pd.DataFrame())
    for _, row in df_org.iterrows():
        tname = clean_str(row.get("Team Name"))
        tk = team_key_of(tname)
        if not tk:
            continue
        teams_by_key[tk] = {
            "team_key": tk,
            "team_name": tname,
            "project": clean_str(row.get("Project")),
            "organization": clean_str(row.get("Organization")) or "Unknown",
            "in_team_org_map": 1,
            "source_file": excel_file,
            "source_sheet": "Team-Org Map",
            "source_row": int(row["_source_row"]),
        }
    source_stats.append({"source": "Project_data.xlsx / Team-Org Map", "rows_read": len(df_org), "rows_loaded": len(teams_by_key), "rows_skipped": len(df_org) - len(teams_by_key)})

    # ------------------------------------------------------------------
    # 2. Sprint Dates
    # ------------------------------------------------------------------
    df_sp = sheets.get("Sprint Dates", pd.DataFrame())
    current_sprint_name = normalize_sprint(raw["copilot_cost"].get("current_sprint", {}).get("name"))
    for _, row in df_sp.iterrows():
        tname = clean_str(row.get("Team"))
        tk = ensure_team(tname, row.get("Project"), excel_file, "Sprint Dates", int(row["_source_row"])) if tname else None
        raw_sp = clean_str(row.get("Sprint Name"))
        norm_sp = normalize_sprint(raw_sp)
        if not norm_sp:
            continue
        tables["sprint"].append(
            {
                "alm": clean_str(row.get("ALM")),
                "project": clean_str(row.get("Project")),
                "team_name": teams_by_key[tk]["team_name"] if tk else tname,
                "team_key": tk,
                "sprint_name": norm_sp,
                "raw_sprint_name": raw_sp,
                "start_date": parse_date_iso(row.get("Sprint Start")),
                "end_date": parse_date_iso(row.get("Sprint End")),
                "is_current": 1 if current_sprint_name and norm_sp == current_sprint_name else 0,
                "source_file": excel_file,
                "source_sheet": "Sprint Dates",
                "source_row": int(row["_source_row"]),
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Sprint Dates", "rows_read": len(df_sp), "rows_loaded": len(tables["sprint"]), "rows_skipped": len(df_sp) - len(tables["sprint"])})

    # ------------------------------------------------------------------
    # 3. Role Definitions & Persona Metrics
    # ------------------------------------------------------------------
    df_role = sheets.get("Role_Definitions", pd.DataFrame())
    for _, row in df_role.iterrows():
        rid = clean_str(row.get("Role_ID"))
        if not rid:
            continue
        tables["role"].append(
            {
                "role_id": rid,
                "display_name": clean_str(row.get("Display_Name")) or rid,
                "description": clean_str(row.get("Description")),
                "source_file": excel_file,
                "source_sheet": "Role_Definitions",
                "source_row": int(row["_source_row"]),
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Role_Definitions", "rows_read": len(df_role), "rows_loaded": len(tables["role"]), "rows_skipped": len(df_role) - len(tables["role"])})

    df_pm = sheets.get("Persona-Metrics", pd.DataFrame())
    for _, row in df_pm.iterrows():
        tables["persona_metric"].append(
            {
                "section": clean_str(row.get("Section")),
                "metric": clean_str(row.get("Metric")),
                "definition": clean_str(row.get("Definition")),
                "source": clean_str(row.get("Source")),
                "status": clean_str(row.get("Status")),
                "cxo": clean_str(row.get("CXO")),
                "business_leader": clean_str(row.get("Business Leader")),
                "product_manager": clean_str(row.get("Product Manager")),
                "product_owner": clean_str(row.get("Product Owner")),
                "devops": clean_str(row.get("DevOps")),
                "scrum_master": clean_str(row.get("Scrum Master")),
                "program_manager": clean_str(row.get("Program Manager")),
                "agile_team": clean_str(row.get("Agile Team")),
                "rationale": clean_str(row.get("Rationale / Decision it drives")),
                "source_file": excel_file,
                "source_sheet": "Persona-Metrics",
                "source_row": int(row["_source_row"]),
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Persona-Metrics", "rows_read": len(df_pm), "rows_loaded": len(tables["persona_metric"]), "rows_skipped": len(df_pm) - len(tables["persona_metric"])})

    # ------------------------------------------------------------------
    # 4. Work Items & Dependencies (Project Data)
    # ------------------------------------------------------------------
    df_wi = sheets.get("Project Data", pd.DataFrame())
    wi_ids: set[int] = set()
    wi_team_by_id: dict[int, tuple[Optional[str], Optional[str]]] = {}
    wi_done_sp_by_team_sprint: dict[tuple[str, str], float] = defaultdict(float)
    known_people_norm: set[str] = set()

    pending_deps: list[tuple[int, int, str, int]] = []
    for _, row in df_wi.iterrows():
        wid = to_int(row.get("ID"))
        srow = int(row["_source_row"])
        if wid is None:
            issues.add("error", "work_item_missing_id", "Work item row missing ID.", excel_file, "Project Data", srow)
            continue
        wi_ids.add(wid)

        tname_raw = clean_str(row.get("Team Name"))
        tk = ensure_team(tname_raw, None, excel_file, "Project Data", srow) if tname_raw else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname_raw
        wi_team_by_id[wid] = (canonical_team, tk)

        status = clean_str(row.get("Status"))
        sgroup = status_map.get(status.lower()) if status else None
        if status and sgroup is None:
            issues.add("warning", "unknown_work_item_status", f"Unmapped status '{status}'.", excel_file, "Project Data", srow, str(wid))

        sp = to_float(row.get("SP"))
        assignee = clean_str(row.get("Assignee"))
        if assignee:
            nk = person_norm_key(assignee)
            if nk:
                known_people_norm.add(nk)

        curr_sprint = normalize_sprint(row.get("Current Sprint"))
        orig_sprint = normalize_sprint(row.get("Original Sprint"))
        issue_type = clean_str(row.get("Issue Type"))

        if sgroup == "done" and issue_type and issue_type.lower() in ("user story", "bug") and tk and curr_sprint and sp is not None:
            wi_done_sp_by_team_sprint[(tk, curr_sprint)] += sp

        rec = {
            "id": wid,
            "team_name": canonical_team,
            "team_key": tk,
            "original_sprint": orig_sprint,
            "current_sprint": curr_sprint,
            "issue_type": issue_type,
            "assignee": assignee,
            "title": clean_str(row.get("Title")),
            "sp": sp,
            "status": status,
            "status_group": sgroup,
            "created_date": parse_date_iso(row.get("Created Date")),
            "activated_date": parse_date_iso(row.get("Activated Date")),
            "state_changed_date": parse_date_iso(row.get("State Changed")),
            "completed_date": parse_date_iso(row.get("Completed Date")),
            "target_date": parse_date_iso(row.get("Target Date")),
            "parent_id": to_int(row.get("Parent")),
            "parent_missing_flag": 0,
            "area": clean_str(row.get("Area")),
            "value_area": clean_str(row.get("Value Area")),
            "release": clean_str(row.get("Release")),
            "severity": clean_str(row.get("Severity")),
            "description_present": clean_str(row.get("Description Present")),
            "acceptance_criteria_present": clean_str(row.get("acceptance criteria present")),
            "child_work_items_present": clean_str(row.get("child work items present")),
            "source_file": excel_file,
            "source_sheet": "Project Data",
            "source_row": srow,
        }
        WorkItemModel.model_validate(rec)
        tables["work_item"].append(rec)

        for pred_id in _parse_id_list(row.get("Predecessor")):
            pending_deps.append((wid, pred_id, "predecessor", srow))
        for succ_id in _parse_id_list(row.get("Successor")):
            pending_deps.append((wid, succ_id, "successor", srow))

    # Flag missing parents
    for rec in tables["work_item"]:
        pid = rec["parent_id"]
        if pid is not None and pid not in wi_ids:
            rec["parent_missing_flag"] = 1
            issues.add(
                "warning",
                "work_item_missing_parent",
                f"Parent ID {pid} not found in Project Data.",
                excel_file,
                "Project Data",
                rec["source_row"],
                str(rec["id"]),
            )

    # Dependencies
    for wid, rel_id, rel_type, srow in pending_deps:
        missing = 1 if rel_id not in wi_ids else 0
        if missing:
            issues.add(
                "warning",
                "dependency_missing_target",
                f"Dependency target ID {rel_id} ({rel_type}) not found in Project Data.",
                excel_file,
                "Project Data",
                srow,
                str(wid),
            )
        tables["work_item_dependency"].append(
            {
                "work_item_id": wid,
                "related_work_item_id": rel_id,
                "relation_type": rel_type,
                "related_missing_flag": missing,
                "source_file": excel_file,
                "source_sheet": "Project Data",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Project Data", "rows_read": len(df_wi), "rows_loaded": len(tables["work_item"]), "rows_skipped": len(df_wi) - len(tables["work_item"])})

    # ------------------------------------------------------------------
    # 5. Capacity & Day Off (Sprint 22-25) - collect known people first
    # ------------------------------------------------------------------
    cap_sheets = [s for s in sheets if s.startswith("Capacity_")]
    cap_read_total = 0
    cap_rows_tmp: list[dict[str, Any]] = []
    person_daily_totals: dict[tuple[str, str, str], float] = defaultdict(float)

    for sname in sorted(cap_sheets):
        df_c = sheets[sname]
        cap_read_total += len(df_c)
        sprint_name = normalize_sprint(sname.split("_", 1)[-1])
        for _, row in df_c.iterrows():
            srow = int(row["_source_row"])
            tname = clean_str(row.get("Team"))
            project = clean_str(row.get("Project"))
            tk = ensure_team(tname, project, excel_file, sname, srow) if tname else None
            canonical_team = teams_by_key[tk]["team_name"] if tk else tname
            person_name = clean_str(row.get("Name"))

            is_team_holiday = person_name == "_TEAM_DAYS_OFF"
            days_off_parsed = _safe_json_loads(row.get("Days Off"))
            if isinstance(days_off_parsed, list):
                for rng in days_off_parsed:
                    if not isinstance(rng, dict):
                        continue
                    sd = parse_date_iso(rng.get("start") or rng.get("startDate") or rng.get("from"))
                    ed = parse_date_iso(rng.get("end") or rng.get("endDate") or rng.get("to"))
                    tables["day_off"].append(
                        {
                            "project": project,
                            "team_name": canonical_team,
                            "team_key": tk,
                            "sprint_name": sprint_name,
                            "person_name": None if is_team_holiday else person_name,
                            "scope": "team" if is_team_holiday else "person",
                            "start_date": sd,
                            "end_date": ed,
                            "source_file": excel_file,
                            "source_sheet": sname,
                            "source_row": srow,
                        }
                    )

            if is_team_holiday:
                continue

            if person_name:
                nk = person_norm_key(person_name)
                if nk:
                    known_people_norm.add(nk)

            cap_day = to_float(row.get("Capacity/Day")) or 0.0
            activity = clean_str(row.get("Activity"))
            rec = {
                "project": project,
                "board_team_path": clean_str(row.get("Board/Team Path")),
                "team_name": canonical_team,
                "team_key": tk,
                "sprint_name": sprint_name,
                "person_name": person_name,
                "activity": activity,
                "capacity_per_day": to_float(row.get("Capacity/Day")),
                "daily_total_for_person": 0.0,
                "exceeds_8h_flag": 0,
                "source_file": excel_file,
                "source_sheet": sname,
                "source_row": srow,
            }
            cap_rows_tmp.append(rec)
            if tk and person_name and sprint_name:
                person_daily_totals[(tk, sprint_name, person_name.lower())] += cap_day

    max_cap_hrs = float(thresholds["daily_capacity_max_hrs"])
    flagged_cap_people: set[tuple[str, str, str]] = set()
    for rec in cap_rows_tmp:
        key = (rec["team_key"] or "", rec["sprint_name"] or "", (rec["person_name"] or "").lower())
        tot = person_daily_totals.get(key, rec["capacity_per_day"] or 0.0)
        rec["daily_total_for_person"] = round(tot, 4)
        if tot > max_cap_hrs:
            rec["exceeds_8h_flag"] = 1
            if key not in flagged_cap_people:
                flagged_cap_people.add(key)
                issues.add(
                    "warning",
                    "capacity_exceeds_8h",
                    f"Person daily capacity total ({tot:.2f} hrs) exceeds {max_cap_hrs:.1f} hrs in {rec['sprint_name']} ({rec['team_name']}).",
                    excel_file,
                    rec["source_sheet"],
                    rec["source_row"],
                )
        tables["capacity"].append(rec)

    source_stats.append(
        {
            "source": "Project_data.xlsx / Capacity_Prodify_Sprint 22-25",
            "rows_read": cap_read_total,
            "rows_loaded": len(tables["capacity"]),
            "rows_skipped": cap_read_total - len(tables["capacity"]),
        }
    )

    # ------------------------------------------------------------------
    # 6. Committed Points
    # ------------------------------------------------------------------
    df_cp = sheets.get("Committed_Points", pd.DataFrame())
    for _, row in df_cp.iterrows():
        srow = int(row["_source_row"])
        tname = clean_str(row.get("Team"))
        project = clean_str(row.get("Project"))
        tk = ensure_team(tname, project, excel_file, "Committed_Points", srow) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        sp_name = normalize_sprint(row.get("Sprint Name"))

        committed = to_float(row.get("Committed Points"))
        completed = to_float(row.get("Completed Points"))
        cap_pts = to_float(row.get("Capacity Points"))
        has_data = 0 if ((committed or 0) == 0 and (completed or 0) == 0 and (cap_pts or 0) == 0) else 1

        wi_done = wi_done_sp_by_team_sprint.get((tk, sp_name), 0.0) if tk and sp_name else None
        disagrees = 0
        if has_data and completed is not None and wi_done is not None and abs(completed - wi_done) > 0.01:
            disagrees = 1
            issues.add(
                "warning",
                "committed_points_vs_work_items_mismatch",
                f"{canonical_team} {sp_name}: sheet completed={completed}, work items done US+Bug SP={wi_done:.2f}.",
                excel_file,
                "Committed_Points",
                srow,
                f"{canonical_team}|{sp_name}",
            )

        tables["committed_points"].append(
            {
                "alm": clean_str(row.get("ALM")),
                "project": project,
                "team_name": canonical_team,
                "team_key": tk,
                "sprint_name": sp_name,
                "committed_points": committed,
                "completed_points": completed,
                "capacity_points": cap_pts,
                "has_data": has_data,
                "work_item_done_sp": round(wi_done, 2) if wi_done is not None else None,
                "disagrees_with_work_items_flag": disagrees,
                "source_file": excel_file,
                "source_sheet": "Committed_Points",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Committed_Points", "rows_read": len(df_cp), "rows_loaded": len(tables["committed_points"]), "rows_skipped": len(df_cp) - len(tables["committed_points"])})

    # ------------------------------------------------------------------
    # 7. Sprint Stability Events (first so we can reconcile totals)
    # ------------------------------------------------------------------
    df_se = sheets.get("Sprint_Stability_Events", pd.DataFrame())
    event_delta_by_ts: dict[tuple[str, str], float] = defaultdict(float)
    for _, row in df_se.iterrows():
        srow = int(row["_source_row"])
        tname = clean_str(row.get("Team"))
        project = clean_str(row.get("Project"))
        tk = ensure_team(tname, project, excel_file, "Sprint_Stability_Events", srow) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        sp_name = normalize_sprint(row.get("Sprint Name"))
        abs_d = to_float(row.get("Abs Delta SP"))
        if tk and sp_name and abs_d is not None:
            event_delta_by_ts[(tk, sp_name)] += abs_d

        changed_by = clean_str(row.get("Changed By"))
        if changed_by:
            nk = person_norm_key(changed_by)
            if nk:
                known_people_norm.add(nk)

        tables["stability_event"].append(
            {
                "alm": clean_str(row.get("ALM")),
                "project": project,
                "team_name": canonical_team,
                "team_key": tk,
                "sprint_name": sp_name,
                "day_index": to_int(row.get("Day Index")),
                "event_date": parse_date_iso(row.get("Event Date")),
                "event_type": clean_str(row.get("Event Type")),
                "item_id": to_int(row.get("Item ID")),
                "item_type": clean_str(row.get("Item Type")),
                "title": clean_str(row.get("Title")),
                "old_sp": to_float(row.get("Old SP")),
                "new_sp": to_float(row.get("New SP")),
                "abs_delta_sp": abs_d,
                "change_pct": to_float(row.get("Change %")),
                "changed_by": changed_by,
                "source_file": excel_file,
                "source_sheet": "Sprint_Stability_Events",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Sprint_Stability_Events", "rows_read": len(df_se), "rows_loaded": len(tables["stability_event"]), "rows_skipped": len(df_se) - len(tables["stability_event"])})

    # ------------------------------------------------------------------
    # 8. Sprint Stability totals
    # ------------------------------------------------------------------
    df_ss = sheets.get("Sprint_Stability", pd.DataFrame())
    for _, row in df_ss.iterrows():
        srow = int(row["_source_row"])
        tname = clean_str(row.get("Team"))
        project = clean_str(row.get("Project"))
        tk = ensure_team(tname, project, excel_file, "Sprint_Stability", srow) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        sp_name = normalize_sprint(row.get("Sprint Name"))

        d1 = to_float(row.get("Day1 Committed SP"))
        abs_d = to_float(row.get("Abs Delta SP"))
        stab_pct = to_float(row.get("Stability %"))
        has_data = 0 if ((d1 or 0) == 0 and (abs_d or 0) == 0 and (stab_pct or 0) == 0) else 1

        ev_sum = event_delta_by_ts.get((tk, sp_name), 0.0) if tk and sp_name else None
        disagrees = 0
        if has_data and abs_d is not None and ev_sum is not None and abs(abs_d - ev_sum) > 0.01:
            disagrees = 1
            issues.add(
                "warning",
                "stability_total_vs_events_mismatch",
                f"{canonical_team} {sp_name}: Sprint_Stability Abs Delta SP={abs_d}, sum(events)={ev_sum:.2f}.",
                excel_file,
                "Sprint_Stability",
                srow,
                f"{canonical_team}|{sp_name}",
            )

        tables["sprint_stability"].append(
            {
                "alm": clean_str(row.get("ALM")),
                "project": project,
                "team_name": canonical_team,
                "team_key": tk,
                "sprint_name": sp_name,
                "day1_committed_sp": d1,
                "abs_delta_sp": abs_d,
                "stability_pct": stab_pct,
                "has_data": has_data,
                "events_abs_delta_sp": round(ev_sum, 2) if ev_sum is not None else None,
                "disagrees_with_events_flag": disagrees,
                "source_file": excel_file,
                "source_sheet": "Sprint_Stability",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Sprint_Stability", "rows_read": len(df_ss), "rows_loaded": len(tables["sprint_stability"]), "rows_skipped": len(df_ss) - len(tables["sprint_stability"])})

    # ------------------------------------------------------------------
    # 9. Burndown Data
    # ------------------------------------------------------------------
    df_bd = sheets.get("Burndown_Data", pd.DataFrame())
    for _, row in df_bd.iterrows():
        srow = int(row["_source_row"])
        tname = clean_str(row.get("Team"))
        project = clean_str(row.get("Project"))
        tk = ensure_team(tname, project, excel_file, "Burndown_Data", srow) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        tables["burndown"].append(
            {
                "alm": clean_str(row.get("ALM")),
                "project": project,
                "team_name": canonical_team,
                "team_key": tk,
                "sprint_name": normalize_sprint(row.get("Sprint")),
                "day_date": parse_date_iso(row.get("Day")),
                "sp_remaining": to_float(row.get("SP Remaining")),
                "hours_remaining": to_float(row.get("Hours Remaining")),
                "source_file": excel_file,
                "source_sheet": "Burndown_Data",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Burndown_Data", "rows_read": len(df_bd), "rows_loaded": len(tables["burndown"]), "rows_skipped": len(df_bd) - len(tables["burndown"])})

    # ------------------------------------------------------------------
    # 10. Process Adherence + Violating Items JSON
    # ------------------------------------------------------------------
    df_pa = sheets.get("Process Adherence", pd.DataFrame())
    pa_id = 0
    for _, row in df_pa.iterrows():
        pa_id += 1
        srow = int(row["_source_row"])
        tname = clean_str(row.get("Team"))
        project = clean_str(row.get("Project"))
        tk = ensure_team(tname, project, excel_file, "Process Adherence", srow) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        sp_name = normalize_sprint(row.get("Sprint"))
        param = clean_str(row.get("Parameter"))
        vcount = to_int(row.get("Violation Count"))
        tot_app = to_int(row.get("Total Applicable"))
        vpct = None if (tot_app is None or tot_app == 0) else to_float(row.get("Violation %"))

        tables["process_adherence"].append(
            {
                "id": pa_id,
                "alm": clean_str(row.get("ALM")),
                "project": project,
                "team_name": canonical_team,
                "team_key": tk,
                "sprint_name": sp_name,
                "parameter": param,
                "violation_count": vcount,
                "total_applicable": tot_app,
                "violation_pct": vpct,
                "source_file": excel_file,
                "source_sheet": "Process Adherence",
                "source_row": srow,
            }
        )

        vj = _safe_json_loads(row.get("Violating Items JSON"))
        if isinstance(vj, list):
            for item in vj:
                if isinstance(item, dict):
                    wid = to_int(item.get("id") or item.get("ID") or item.get("work_item_id"))
                    title = clean_str(item.get("title") or item.get("Title"))
                else:
                    wid = to_int(item)
                    title = None
                tables["adherence_violation"].append(
                    {
                        "adherence_id": pa_id,
                        "team_name": canonical_team,
                        "team_key": tk,
                        "sprint_name": sp_name,
                        "parameter": param,
                        "work_item_id": wid,
                        "item_title": title,
                        "raw_json": json.dumps(item) if not isinstance(item, str) else item,
                        "source_file": excel_file,
                        "source_sheet": "Process Adherence",
                        "source_row": srow,
                    }
                )
    source_stats.append({"source": "Project_data.xlsx / Process Adherence", "rows_read": len(df_pa), "rows_loaded": len(tables["process_adherence"]), "rows_skipped": len(df_pa) - len(tables["process_adherence"])})

    # ------------------------------------------------------------------
    # 11. Flow (Sprint 22-24) + State_Dates_JSON expansion
    # ------------------------------------------------------------------
    flow_sheets = [s for s in sheets if s.startswith("Flow_")]
    flow_read_total = 0
    flow_id = 0
    for sname in sorted(flow_sheets):
        df_f = sheets[sname]
        flow_read_total += len(df_f)
        for _, row in df_f.iterrows():
            flow_id += 1
            srow = int(row["_source_row"])
            wid = to_int(row.get("ID"))
            src_team = clean_str(row.get("Team"))
            sp_name = normalize_sprint(row.get("Sprint")) or normalize_sprint(sname.split("_", 1)[-1])

            if wid is not None and wid in wi_team_by_id:
                team_name, tk = wi_team_by_id[wid]
            else:
                tk = ensure_team(src_team, None, excel_file, sname, srow) if src_team else None
                team_name = teams_by_key[tk]["team_name"] if tk else src_team
                if wid is not None:
                    issues.add(
                        "warning",
                        "flow_work_item_missing",
                        f"Flow row references work item ID {wid} not found in Project Data; kept source_team.",
                        excel_file,
                        sname,
                        srow,
                        str(wid),
                    )

            tables["flow"].append(
                {
                    "id": flow_id,
                    "work_item_id": wid,
                    "title": clean_str(row.get("Title")),
                    "issue_type": clean_str(row.get("Type")),
                    "team_name": team_name,
                    "team_key": tk,
                    "source_team": src_team,
                    "assignee": clean_str(row.get("Assignee")),
                    "current_state": clean_str(row.get("Current State")),
                    "sprint_name": sp_name,
                    "new_hrs": to_float(row.get("New_hrs")),
                    "refined_hrs": to_float(row.get("Refined_hrs")),
                    "active_hrs": to_float(row.get("Active_hrs")),
                    "resolved_hrs": to_float(row.get("Resolved_hrs")),
                    "reopened_hrs": to_float(row.get("Reopened_hrs")),
                    "testing_hrs": to_float(row.get("Testing_hrs")),
                    "closed_hrs": to_float(row.get("Closed_hrs")),
                    "total_cycle_time_hrs": to_float(row.get("Total_Cycle_Time_hrs")),
                    "source_file": excel_file,
                    "source_sheet": sname,
                    "source_row": srow,
                }
            )

            sd_json = _safe_json_loads(row.get("State_Dates_JSON"))
            if isinstance(sd_json, dict):
                for state_name, intervals in sd_json.items():
                    if isinstance(intervals, list):
                        for iv in intervals:
                            if isinstance(iv, dict):
                                tables["flow_state_interval"].append(
                                    {
                                        "flow_id": flow_id,
                                        "work_item_id": wid,
                                        "sprint_name": sp_name,
                                        "state": state_name,
                                        "entered_at": parse_timestamp_utc(iv.get("start") or iv.get("entered") or iv.get("from")),
                                        "exited_at": parse_timestamp_utc(iv.get("end") or iv.get("exited") or iv.get("to")),
                                        "duration_hrs": to_float(iv.get("duration_hrs") or iv.get("hours")),
                                        "source_file": excel_file,
                                        "source_sheet": sname,
                                        "source_row": srow,
                                    }
                                )
                    elif isinstance(intervals, dict):
                        tables["flow_state_interval"].append(
                            {
                                "flow_id": flow_id,
                                "work_item_id": wid,
                                "sprint_name": sp_name,
                                "state": state_name,
                                "entered_at": parse_timestamp_utc(intervals.get("start") or intervals.get("entered") or intervals.get("from")),
                                "exited_at": parse_timestamp_utc(intervals.get("end") or intervals.get("exited") or intervals.get("to")),
                                "duration_hrs": to_float(intervals.get("duration_hrs") or intervals.get("hours")),
                                "source_file": excel_file,
                                "source_sheet": sname,
                                "source_row": srow,
                            }
                        )
            elif isinstance(sd_json, list):
                for iv in sd_json:
                    if isinstance(iv, dict):
                        tables["flow_state_interval"].append(
                            {
                                "flow_id": flow_id,
                                "work_item_id": wid,
                                "sprint_name": sp_name,
                                "state": clean_str(iv.get("state") or iv.get("State")),
                                "entered_at": parse_timestamp_utc(iv.get("start") or iv.get("entered") or iv.get("from")),
                                "exited_at": parse_timestamp_utc(iv.get("end") or iv.get("exited") or iv.get("to")),
                                "duration_hrs": to_float(iv.get("duration_hrs") or iv.get("hours")),
                                "source_file": excel_file,
                                "source_sheet": sname,
                                "source_row": srow,
                            }
                        )
    source_stats.append(
        {
            "source": "Project_data.xlsx / Flow_Prodify_Sprint 22-24",
            "rows_read": flow_read_total,
            "rows_loaded": len(tables["flow"]),
            "rows_skipped": flow_read_total - len(tables["flow"]),
        }
    )

    # ------------------------------------------------------------------
    # 12. Backlog Data (snapshot)
    # ------------------------------------------------------------------
    df_bl = sheets.get("Backlog Data", pd.DataFrame())
    for _, row in df_bl.iterrows():
        srow = int(row["_source_row"])
        tname = clean_str(row.get("Team"))
        project = clean_str(row.get("Project"))
        tk = ensure_team(tname, project, excel_file, "Backlog Data", srow) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        tables["backlog_snapshot"].append(
            {
                "project": project,
                "team_name": canonical_team,
                "team_key": tk,
                "business_sp": to_float(row.get("Business SP")),
                "business_pct": to_float(row.get("Business %")),
                "technical_sp": to_float(row.get("Technical SP")),
                "technical_pct": to_float(row.get("Technical %")),
                "total_sp": to_float(row.get("Total SP")),
                "completed_sp": to_float(row.get("Completed SP")),
                "remain_sp": to_float(row.get("Remain SP")),
                "refined_sp": to_float(row.get("Refined SP")),
                "pending_refinement_sp": to_float(row.get("Pending Refinement SP")),
                "avg_velocity": to_float(row.get("Avg Velocity")),
                "avg_size": to_float(row.get("Avg Size")),
                "tech_debt_sp": to_float(row.get("Tech Debt SP")),
                "sprints_required": to_float(row.get("Sprints Required")),
                "source_file": excel_file,
                "source_sheet": "Backlog Data",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Backlog Data", "rows_read": len(df_bl), "rows_loaded": len(tables["backlog_snapshot"]), "rows_skipped": len(df_bl) - len(tables["backlog_snapshot"])})

    # ------------------------------------------------------------------
    # 13. Delivery Performance (skip _meta row, record sprints_used)
    # ------------------------------------------------------------------
    df_dp = sheets.get("Delivery_Performance", pd.DataFrame())
    meta_sprints_used: Optional[str] = None
    dp_skipped = 0
    for _, row in df_dp.iterrows():
        ds = clean_str(row.get("Dataset"))
        if ds == "_meta":
            meta_sprints_used = clean_str(row.get("Project"))
            dp_skipped += 1
            continue
        srow = int(row["_source_row"])
        tname = clean_str(row.get("Team"))
        project = clean_str(row.get("Project"))
        tk = ensure_team(tname, project, excel_file, "Delivery_Performance", srow) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        tables["delivery_performance"].append(
            {
                "dataset": ds,
                "team_name": canonical_team,
                "team_key": tk,
                "project": project,
                "metric_x": to_float(row.get("Metric X")),
                "metric_y": to_float(row.get("Metric Y")),
                "label_x": clean_str(row.get("Label X")),
                "label_y": clean_str(row.get("Label Y")),
                "meta_sprints_used": meta_sprints_used,
                "source_file": excel_file,
                "source_sheet": "Delivery_Performance",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Delivery_Performance", "rows_read": len(df_dp), "rows_loaded": len(tables["delivery_performance"]), "rows_skipped": dp_skipped})

    # ------------------------------------------------------------------
    # 14. Copilot Developer Day (Tokens_Copilot)
    # ------------------------------------------------------------------
    df_tc = sheets.get("Tokens_Copilot", pd.DataFrame())
    for _, row in df_tc.iterrows():
        srow = int(row["_source_row"])
        dev = clean_str(row.get("Developer"))
        matched = 1 if (dev and person_norm_key(dev) in known_people_norm) else 0
        if dev and not matched:
            issues.add(
                "info",
                "unmatched_login_copilot_dev",
                "Copilot developer login did not match any Project Data / Capacity person name.",
                excel_file,
                "Tokens_Copilot",
                srow,
                "unmatched_login",
            )
        tables["copilot_developer_day"].append(
            {
                "day_date": parse_date_iso(row.get("Date")),
                "developer": dev,
                "developer_matched_flag": matched,
                "tokens": to_int(row.get("Tokens")),
                "interactions": to_int(row.get("Interactions")),
                "lines_added": to_int(row.get("Lines added")),
                "lines_deleted": to_int(row.get("Lines deleted")),
                "repo": strip_repo_org(row.get("Repo")),
                "branch": clean_str(row.get("Branch")),
                "source_file": excel_file,
                "source_sheet": "Tokens_Copilot",
                "source_row": srow,
            }
        )
    source_stats.append({"source": "Project_data.xlsx / Tokens_Copilot", "rows_read": len(df_tc), "rows_loaded": len(tables["copilot_developer_day"]), "rows_skipped": len(df_tc) - len(tables["copilot_developer_day"])})

    # ------------------------------------------------------------------
    # 15. GitHub Pull Requests
    # ------------------------------------------------------------------
    pr_file = raw["github_prs_file"]
    pr_list = raw["github_prs"].get("prs", [])
    large_threshold = int(thresholds["pr_large_changed_lines"])
    pr_id = 0
    for idx, pr in enumerate(pr_list):
        pr_id += 1
        tname = clean_str(pr.get("team"))
        tk = ensure_team(tname, None, pr_file, "prs", idx) if tname else None
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname

        created_at = parse_timestamp_utc(pr.get("created_at"))
        merged_at = parse_timestamp_utc(pr.get("merged_at"))
        is_merged = 1 if pr.get("is_merged") else 0
        approval_at = parse_timestamp_utc(pr.get("approval_at"))
        merged_by = clean_str(pr.get("merged_by"))
        author = clean_str(pr.get("author"))
        additions = to_int(pr.get("additions")) or 0
        deletions = to_int(pr.get("deletions")) or 0
        changed_lines = additions + deletions

        reviewers = pr.get("reviewers") or []
        human_rev_count = 0
        for rev in reviewers:
            login = clean_str(rev)
            if not login:
                continue
            is_bot = 1 if login.lower().endswith("[bot]") else 0
            if not is_bot:
                human_rev_count += 1
            matched = 1 if (not is_bot and person_norm_key(login) in known_people_norm) else 0
            if not is_bot and not matched:
                issues.add("info", "unmatched_login_pr_reviewer", "PR reviewer login did not match any known person.", pr_file, "prs.reviewers", idx, f"PR#{pr.get('number')}")
            tables["pr_reviewer"].append(
                {
                    "pull_request_id": pr_id,
                    "reviewer_login": login,
                    "is_bot": is_bot,
                    "matched_person_flag": matched,
                    "source_file": pr_file,
                    "source_sheet": f"prs[{idx}].reviewers",
                    "source_row": idx,
                }
            )

        for wi_id_raw in pr.get("work_item_ids") or []:
            wid = to_int(wi_id_raw)
            if wid is None:
                continue
            missing = 1 if wid not in wi_ids else 0
            if missing:
                issues.add("warning", "pr_work_item_missing", f"PR links to work item ID {wid} not found in Project Data.", pr_file, "prs.work_item_ids", idx, f"PR#{pr.get('number')}")
            tables["pr_work_item"].append(
                {
                    "pull_request_id": pr_id,
                    "work_item_id": wid,
                    "work_item_missing_flag": missing,
                    "source_file": pr_file,
                    "source_sheet": f"prs[{idx}].work_item_ids",
                    "source_row": idx,
                }
            )

        flag_large = 1 if changed_lines > large_threshold else 0
        flag_self_merged = 1 if (is_merged and merged_by and author and merged_by.lower() == author.lower()) else 0
        flag_no_approval = 1 if (is_merged and approval_at is None) else 0
        flag_before_window = 1 if (created_at and created_at[:10] < pr_window_start) else 0

        if flag_large:
            issues.add("warning", "pr_large_over_5000_lines", f"PR #{pr.get('number')} has {changed_lines} changed lines.", pr_file, "prs", idx, f"{pr.get('repo')}#{pr.get('number')}")
        if flag_self_merged:
            issues.add("warning", "pr_self_merged", f"PR #{pr.get('number')} was self-merged.", pr_file, "prs", idx, f"{pr.get('repo')}#{pr.get('number')}")
        if flag_no_approval:
            issues.add("warning", "pr_merged_without_approval", f"PR #{pr.get('number')} was merged without approval_at.", pr_file, "prs", idx, f"{pr.get('repo')}#{pr.get('number')}")
        if flag_before_window:
            issues.add("info", "pr_created_before_window", f"PR #{pr.get('number')} created on {created_at[:10]} (before {pr_window_start}); kept.", pr_file, "prs", idx, f"{pr.get('repo')}#{pr.get('number')}")

        author_matched = 1 if (author and person_norm_key(author) in known_people_norm) else 0
        if author and not author_matched:
            issues.add("info", "unmatched_login_pr_author", "PR author login did not match any known person.", pr_file, "prs", idx, f"PR#{pr.get('number')}")

        rec = {
            "id": pr_id,
            "team_name": canonical_team,
            "team_key": tk,
            "repo": strip_repo_org(pr.get("repo")),
            "pr_number": to_int(pr.get("number")),
            "title": clean_str(pr.get("title")),
            "state": clean_str(pr.get("state")),
            "is_merged": is_merged,
            "base_branch": clean_str(pr.get("base_branch")),
            "source_branch": clean_str(pr.get("source_branch")),
            "created_at": created_at,
            "review_requested_at": parse_timestamp_utc(pr.get("review_requested_at")),
            "first_review_at": parse_timestamp_utc(pr.get("first_review_at")),
            "approval_at": approval_at,
            "merged_at": merged_at if is_merged else None,
            "cycle_time_hrs": to_float(pr.get("cycle_time_hrs")) if is_merged else None,
            "pickup_time_hrs": to_float(pr.get("pickup_time_hrs")),
            "human_pickup_time_hrs": to_float(pr.get("human_pickup_time_hrs")),
            "review_time_hrs": to_float(pr.get("review_time_hrs")),
            "additions": additions,
            "deletions": deletions,
            "changed_lines": changed_lines,
            "size": clean_str(pr.get("size")),
            "review_comments": to_int(pr.get("review_comments")),
            "reviewer_count": to_int(pr.get("reviewer_count")),
            "human_reviewer_count": human_rev_count,
            "total_commits": to_int(pr.get("total_commits")),
            "rework_commits": to_int(pr.get("rework_commits")),
            "rework_rate": to_float(pr.get("rework_rate")),
            "author_type": clean_str(pr.get("author_type")),
            "author": author,
            "author_matched_flag": author_matched,
            "merged_by": merged_by if is_merged else None,
            "flag_large_pr": flag_large,
            "flag_self_merged": flag_self_merged,
            "flag_merged_no_approval": flag_no_approval,
            "flag_created_before_window": flag_before_window,
            "source_file": pr_file,
            "source_sheet": "prs",
            "source_row": idx,
        }
        PullRequestModel.model_validate(rec)
        tables["pull_request"].append(rec)
    source_stats.append({"source": f"{pr_file} / prs", "rows_read": len(pr_list), "rows_loaded": len(tables["pull_request"]), "rows_skipped": len(pr_list) - len(tables["pull_request"])})

    # ------------------------------------------------------------------
    # 16. GitHub Commits by Sprint + team_repo + merged_pr_activity
    # ------------------------------------------------------------------
    cm_file = raw["github_commits_file"]
    cm_data = raw["github_commits"]

    tr_idx = 0
    for tname, repos in (cm_data.get("team_repos") or {}).items():
        tk = ensure_team(tname, None, cm_file, "team_repos", tr_idx)
        canonical_team = teams_by_key[tk]["team_name"] if tk else tname
        for repo in repos:
            tables["team_repo"].append(
                {
                    "team_name": canonical_team,
                    "team_key": tk,
                    "repo": strip_repo_org(repo),
                    "source_file": cm_file,
                    "source_sheet": f"team_repos.{tname}",
                    "source_row": tr_idx,
                }
            )
            tr_idx += 1

    outlier_threshold = int(thresholds["pr_outlier_added_lines"])
    outlier_lines_by_sprint: dict[str, int] = defaultdict(int)
    for sp_idx, sp in enumerate(cm_data.get("sprints") or []):
        sp_name = normalize_sprint(sp.get("sprint"))
        s_start = parse_date_iso(sp.get("start_date"))
        s_end = parse_date_iso(sp.get("end_date"))

        for r_idx, r in enumerate(sp.get("by_repo") or []):
            raw_repo = clean_str(r.get("repo"))
            tables["commit_sprint_repo"].append(
                {
                    "sprint_name": sp_name,
                    "start_date": s_start,
                    "end_date": s_end,
                    "org": clean_str(r.get("org")),
                    "repo": strip_repo_org(raw_repo),
                    "raw_repo": raw_repo,
                    "commits": to_int(r.get("commits")),
                    "additions": to_int(r.get("additions")),
                    "deletions": to_int(r.get("deletions")),
                    "source_file": cm_file,
                    "source_sheet": f"sprints[{sp_idx}].by_repo",
                    "source_row": r_idx,
                }
            )

        for a_idx, a in enumerate(sp.get("by_author") or []):
            author = clean_str(a.get("author"))
            matched = 1 if (author and person_norm_key(author) in known_people_norm) else 0
            if author and not matched:
                issues.add("info", "unmatched_login_commit_author", "Commit author login did not match any known person.", cm_file, f"sprints[{sp_idx}].by_author", a_idx, sp_name)
            tables["commit_sprint_author"].append(
                {
                    "sprint_name": sp_name,
                    "start_date": s_start,
                    "end_date": s_end,
                    "author": author,
                    "author_matched_flag": matched,
                    "commits": to_int(a.get("commits")),
                    "additions": to_int(a.get("additions")),
                    "deletions": to_int(a.get("deletions")),
                    "source_file": cm_file,
                    "source_sheet": f"sprints[{sp_idx}].by_author",
                    "source_row": a_idx,
                }
            )

        for m_idx, m in enumerate(sp.get("merged_pr_activity") or []):
            adds = to_int(m.get("additions")) or 0
            is_outlier = 1 if adds > outlier_threshold else 0
            raw_repo = clean_str(m.get("repo"))
            clean_repo = strip_repo_org(raw_repo)
            if is_outlier:
                outlier_lines_by_sprint[sp_name] += adds
                issues.add(
                    "warning",
                    "merged_pr_outlier_gt_500k",
                    f"Merged PR #{m.get('pr_number')} in {clean_repo} ({sp_name}) added {adds} lines (> {outlier_threshold}).",
                    cm_file,
                    f"sprints[{sp_idx}].merged_pr_activity",
                    m_idx,
                    f"{clean_repo}#{m.get('pr_number')}",
                )
            author = clean_str(m.get("author"))
            matched = 1 if (author and person_norm_key(author) in known_people_norm) else 0
            tables["merged_pr_activity"].append(
                {
                    "sprint_name": sp_name,
                    "day_date": parse_date_iso(m.get("day")),
                    "repo": clean_repo,
                    "raw_repo": raw_repo,
                    "pr_number": to_int(m.get("pr_number")),
                    "title": clean_str(m.get("title")),
                    "author": author,
                    "author_matched_flag": matched,
                    "additions": adds,
                    "deletions": to_int(m.get("deletions")) or 0,
                    "is_outlier_gt_500k": is_outlier,
                    "source_file": cm_file,
                    "source_sheet": f"sprints[{sp_idx}].merged_pr_activity",
                    "source_row": m_idx,
                }
            )

    source_stats.append({"source": f"{cm_file} / by_repo", "rows_read": len(tables["commit_sprint_repo"]), "rows_loaded": len(tables["commit_sprint_repo"]), "rows_skipped": 0})
    source_stats.append({"source": f"{cm_file} / by_author", "rows_read": len(tables["commit_sprint_author"]), "rows_loaded": len(tables["commit_sprint_author"]), "rows_skipped": 0})
    source_stats.append({"source": f"{cm_file} / merged_pr_activity", "rows_read": len(tables["merged_pr_activity"]), "rows_loaded": len(tables["merged_pr_activity"]), "rows_skipped": 0})

    # ------------------------------------------------------------------
    # 17. Copilot Usage
    # ------------------------------------------------------------------
    cu_file = raw["copilot_usage_file"]
    cu_data = raw["copilot_usage"]

    contrib_list = cu_data.get("copilot_code_contribution_by_sprint") or []
    for idx, c in enumerate(contrib_list):
        sp_name = normalize_sprint(c.get("sprint"))
        total_added = to_int(c.get("lines_added_total")) or 0
        copilot_added = to_int(c.get("lines_added_by_copilot")) or 0
        outlier_excl = outlier_lines_by_sprint.get(sp_name, 0)
        adj_total = max(total_added - outlier_excl, 0) if outlier_excl > 0 else total_added
        adj_pct = round((copilot_added / adj_total) * 100.0, 2) if adj_total > 0 else None
        note = (
            f"Adjusted by excluding {outlier_excl} added lines from >{outlier_threshold} line outlier PR(s), assuming none were written by Copilot."
            if outlier_excl > 0
            else "No outlier PR (>500,000 added lines) in this sprint."
        )
        tables["copilot_contribution_sprint"].append(
            {
                "sprint_name": sp_name,
                "start_date": parse_date_iso(c.get("start_date")),
                "end_date": parse_date_iso(c.get("end_date")),
                "lines_added_total": total_added,
                "lines_added_by_copilot": copilot_added,
                "copilot_contribution_pct": to_float(c.get("copilot_contribution_pct")),
                "outlier_lines_excluded": outlier_excl,
                "adjusted_lines_added_total": adj_total,
                "adjusted_copilot_contribution_pct": adj_pct,
                "adjustment_note": note,
                "source_file": cu_file,
                "source_sheet": "copilot_code_contribution_by_sprint",
                "source_row": idx,
            }
        )

    ms_idx = 0
    for sp_raw, models in (cu_data.get("models_by_sprint") or {}).items():
        sp_name = normalize_sprint(sp_raw)
        for model_name, vals in models.items():
            tables["copilot_model_sprint"].append(
                {
                    "sprint_name": sp_name,
                    "model": str(model_name),
                    "code_generations": to_int(vals.get("code_generations")) or 0,
                    "interactions": to_int(vals.get("interactions")) or 0,
                    "source_file": cu_file,
                    "source_sheet": f"models_by_sprint.{sp_raw}",
                    "source_row": ms_idx,
                }
            )
            ms_idx += 1

    md_list = cu_data.get("models_by_day") or []
    for idx, m in enumerate(md_list):
        rec = {
            "day_date": parse_date_iso(m.get("date")),
            "sprint_name": normalize_sprint(m.get("sprint")),
            "model": str(m.get("model")),
            "code_generations": to_int(m.get("code_generations")) or 0,
            "interactions": to_int(m.get("interactions")) or 0,
            "source_file": cu_file,
            "source_sheet": "models_by_day",
            "source_row": idx,
        }
        CopilotModelDayModel.model_validate(rec)
        tables["copilot_model_day"].append(rec)

    source_stats.append({"source": f"{cu_file} / models_by_day", "rows_read": len(md_list), "rows_loaded": len(tables["copilot_model_day"]), "rows_skipped": len(md_list) - len(tables["copilot_model_day"])})

    # ------------------------------------------------------------------
    # 18. Copilot Cost (6 explicit breakdowns - never add together!)
    # ------------------------------------------------------------------
    cc_file = raw["copilot_cost_file"]
    cc_data = raw["copilot_cost"]
    currency = clean_str(cc_data.get("currency")) or "USD"

    def _add_cost(breakdown: str, idx: int, sheet_path: str, vals: dict[str, Any], day_date=None, sprint_name=None, team_group=None, sku=None, org=None):
        rec = {
            "breakdown": breakdown,
            "day_date": day_date,
            "sprint_name": sprint_name,
            "team_group": team_group,
            "sku": sku,
            "organization": org,
            "currency": currency,
            "gross_usd": to_float(vals.get("gross_usd")),
            "net_usd": to_float(vals.get("net_usd")),
            "discount_usd": to_float(vals.get("discount_usd")),
            "quantity": to_float(vals.get("quantity")),
            "source_file": cc_file,
            "source_sheet": sheet_path,
            "source_row": idx,
        }
        CopilotCostModel.model_validate(rec)
        tables["copilot_cost"].append(rec)

    # by_sprint
    for i, (sp_raw, vals) in enumerate((cc_data.get("by_sprint") or {}).items()):
        _add_cost("sprint", i, "by_sprint", vals, sprint_name=normalize_sprint(sp_raw))

    # by_sprint_by_sku
    i = 0
    for sp_raw, sku_dict in (cc_data.get("by_sprint_by_sku") or {}).items():
        sp_norm = normalize_sprint(sp_raw)
        for sku_name, vals in sku_dict.items():
            _add_cost("sprint_sku", i, f"by_sprint_by_sku.{sp_raw}", vals, sprint_name=sp_norm, sku=str(sku_name))
            i += 1

    # by_team_by_sprint
    i = 0
    for t_grp, sp_dict in (cc_data.get("by_team_by_sprint") or {}).items():
        for sp_raw, vals in sp_dict.items():
            _add_cost("team_sprint", i, f"by_team_by_sprint.{t_grp}", vals, sprint_name=normalize_sprint(sp_raw), team_group=str(t_grp))
            i += 1

    # by_org_by_sprint
    i = 0
    for org_name, sp_dict in (cc_data.get("by_org_by_sprint") or {}).items():
        for sp_raw, vals in sp_dict.items():
            _add_cost("org_sprint", i, f"by_org_by_sprint.{org_name}", vals, sprint_name=normalize_sprint(sp_raw), org=str(org_name))
            i += 1

    # by_date
    for i, (d_str, vals) in enumerate((cc_data.get("by_date") or {}).items()):
        _add_cost("date", i, "by_date", vals, day_date=parse_date_iso(d_str))

    # by_team_by_date
    i = 0
    for t_grp, d_dict in (cc_data.get("by_team_by_date") or {}).items():
        for d_str, vals in d_dict.items():
            _add_cost("team_date", i, f"by_team_by_date.{t_grp}", vals, day_date=parse_date_iso(d_str), team_group=str(t_grp))
            i += 1

    source_stats.append({"source": f"{cc_file} / all 6 breakdowns", "rows_read": len(tables["copilot_cost"]), "rows_loaded": len(tables["copilot_cost"]), "rows_skipped": 0})

    # Finalize teams list
    tables["team"] = list(teams_by_key.values())

    # ------------------------------------------------------------------
    # 19. Source Freshness (activity dates only; future planned excluded)
    # ------------------------------------------------------------------
    def _minmax(vals: list[Optional[str]], cap_at_as_of: bool = True) -> tuple[Optional[str], Optional[str]]:
        clean = sorted(v[:10] for v in vals if v)
        if cap_at_as_of:
            clean = [v for v in clean if v <= as_of_date]
        if not clean:
            return None, None
        return clean[0], clean[-1]

    freshness_specs = [
        ("work_items_completed", "daily", [r["completed_date"] for r in tables["work_item"]], 0, "Activity completion dates in Project Data", excel_file),
        ("work_items_target_date", "daily", [r["target_date"] for r in tables["work_item"]], 1, "Future planned target dates (not used for activity freshness)", excel_file),
        ("pull_requests_merged", "daily", [r["merged_at"] for r in tables["pull_request"] if r["is_merged"]], 0, "Merged PR timestamps (UTC)", pr_file),
        ("pull_requests_created", "daily", [r["created_at"] for r in tables["pull_request"]], 0, "Created PR timestamps (UTC)", pr_file),
        ("commits_by_sprint", "sprint", [r["end_date"] for r in tables["commit_sprint_repo"]], 0, "Sprint-level commit totals only; daily merged PR detail in merged_pr_activity", cm_file),
        ("merged_pr_activity", "daily", [r["day_date"] for r in tables["merged_pr_activity"]], 0, "Daily merged PR activity from commits JSON", cm_file),
        ("copilot_model_day", "daily", [r["day_date"] for r in tables["copilot_model_day"]], 0, f"data_last_day in source JSON: {cu_data.get('data_last_day')}", cu_file),
        ("copilot_developer_day", "daily", [r["day_date"] for r in tables["copilot_developer_day"]], 0, "Tokens_Copilot sheet daily records", excel_file),
        ("copilot_cost_daily", "daily", [r["day_date"] for r in tables["copilot_cost"] if r["breakdown"] == "date"], 0, "Daily Copilot billing cost (breakdown='date')", cc_file),
        ("burndown", "daily", [r["day_date"] for r in tables["burndown"]], 0, "Sprint burndown remaining SP/hours", excel_file),
        ("stability_events", "daily", [r["event_date"] for r in tables["stability_event"]], 0, "Scope change event dates", excel_file),
        ("capacity", "sprint", [r["end_date"] for r in tables["sprint"] if r["sprint_name"] in {c["sprint_name"] for c in tables["capacity"]}], 1, "Planned capacity (includes future sprints)", excel_file),
        ("backlog_snapshot", "snapshot", [as_of_date] if tables["backlog_snapshot"] else [], 0, "Point-in-time snapshot, not weekly series", excel_file),
        ("delivery_performance", "snapshot", [as_of_date] if tables["delivery_performance"] else [], 0, f"Multi-sprint snapshot: {meta_sprints_used}", excel_file),
    ]
    for ds_name, grain, vals, is_future, notes, sfile in freshness_specs:
        e_date, l_date = _minmax(vals, cap_at_as_of=(is_future == 0))
        tables["source_freshness"].append(
            {
                "dataset": ds_name,
                "grain": grain,
                "earliest_date": e_date,
                "latest_date": l_date,
                "row_count": sum(1 for v in vals if v),
                "is_future_planned": is_future,
                "notes": notes,
                "source_file": sfile,
            }
        )

    # Load issues table
    tables["load_issue"] = issues.issues

    return {
        "tables": dict(tables),
        "source_stats": source_stats,
        "issues": issues.issues,
    }
