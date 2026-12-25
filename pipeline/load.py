"""Load raw Excel sheets and JSON files from data/ without modifying sources."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
import yaml


def load_yaml(path: Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_excel_sheets(excel_path: Path) -> dict[str, pd.DataFrame]:
    """Read every sheet in Project_data.xlsx preserving exact 1-based Excel row numbers."""
    wb = openpyxl.load_workbook(excel_path, data_only=True, read_only=True)
    sheets: dict[str, pd.DataFrame] = {}
    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows_iter = ws.iter_rows(values_only=True)
            try:
                raw_headers = list(next(rows_iter))
            except StopIteration:
                sheets[sheet_name] = pd.DataFrame()
                continue

            headers = [
                str(h).strip() if h is not None else f"_col_{idx}"
                for idx, h in enumerate(raw_headers)
            ]
            data_rows: list[dict[str, Any]] = []
            for excel_row_num, row_vals in enumerate(rows_iter, start=2):
                if all(v is None or (isinstance(v, str) and v.strip() == "") for v in row_vals):
                    continue
                rec = {headers[i]: (row_vals[i] if i < len(row_vals) else None) for i in range(len(headers))}
                rec["_source_row"] = excel_row_num
                data_rows.append(rec)

            df = pd.DataFrame(data_rows)
            if not df.empty:
                df["_source_sheet"] = sheet_name
                df["_source_file"] = excel_path.name
            sheets[sheet_name] = df
    finally:
        wb.close()
    return sheets


def load_json_file(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_all_sources(settings: dict[str, Any], root_dir: Path) -> dict[str, Any]:
    paths = settings["paths"]
    data_dir = root_dir / paths["data_dir"]
    excel_path = data_dir / paths["excel_file"]
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel input not found: {excel_path}")

    excel_sheets = load_excel_sheets(excel_path)
    return {
        "excel_file": paths["excel_file"],
        "excel_sheets": excel_sheets,
        "github_prs_file": paths["github_prs_file"],
        "github_prs": load_json_file(data_dir / paths["github_prs_file"]),
        "github_commits_file": paths["github_commits_file"],
        "github_commits": load_json_file(data_dir / paths["github_commits_file"]),
        "copilot_usage_file": paths["copilot_usage_file"],
        "copilot_usage": load_json_file(data_dir / paths["copilot_usage_file"]),
        "copilot_cost_file": paths["copilot_cost_file"],
        "copilot_cost": load_json_file(data_dir / paths["copilot_cost_file"]),
    }
