"""CLI entry point: rebuild data/newspaper.db deterministically with `python -m pipeline.build`."""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path

from pipeline.clean import transform_all
from pipeline.load import load_all_sources, load_yaml
from pipeline.store import rebuild_database

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("pipeline.build")


def write_validation_report(
    report_path: Path,
    source_stats: list[dict],
    tables: dict[str, list[dict]],
    issues: list[dict],
) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    rule_counts = Counter((i["severity"], i["rule"]) for i in issues)

    lines = [
        "# Validation Report",
        "",
        "Generated automatically by `python -m pipeline.build`. No personal records or names are printed.",
        "",
        "## 1. Source Load Summary",
        "",
        "| Source | Rows Read | Rows Loaded | Rows Skipped |",
        "|---|---:|---:|---:|",
    ]
    for s in source_stats:
        lines.append(
            f"| {s['source']} | {s['rows_read']} | {s['rows_loaded']} | {s['rows_skipped']} |"
        )

    lines.extend(
        [
            "",
            "## 2. Database Table Row Counts",
            "",
            "| Table | Row Count |",
            "|---|---:|",
        ]
    )
    for tbl in sorted(tables.keys()):
        lines.append(f"| `{tbl}` | {len(tables[tbl])} |")

    lines.extend(
        [
            "",
            "## 3. Load Issues by Rule",
            "",
            f"Total issues flagged: **{len(issues)}**",
            "",
            "| Severity | Rule | Count |",
            "|---|---|---:|",
        ]
    )
    for (sev, rule), cnt in sorted(rule_counts.items(), key=lambda x: (-x[1], x[0][0], x[0][1])):
        lines.append(f"| {sev} | `{rule}` | {cnt} |")

    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    root_dir = Path(__file__).resolve().parent.parent
    settings = load_yaml(root_dir / "config" / "settings.yaml")
    roles_cfg = load_yaml(root_dir / "config" / "roles.yaml")

    log.info("Loading raw input files from %s ...", settings["paths"]["data_dir"])
    raw = load_all_sources(settings, root_dir)

    log.info("Validating and cleaning records ...")
    result = transform_all(raw, settings)
    tables = result["tables"]
    source_stats = result["source_stats"]
    issues = result["issues"]

    db_path = root_dir / settings["paths"]["db_path"]
    log.info("Rebuilding SQLite database at %s ...", db_path)
    rebuild_database(
        db_path=db_path,
        schema_sql_path=root_dir / "sql" / "schema.sql",
        views_sql_path=root_dir / "sql" / "views.sql",
        tables=tables,
        agile_team_default=roles_cfg.get("default_agile_team", "MosaicHub"),
    )

    report_path = root_dir / "reports" / "validation_report.md"
    write_validation_report(report_path, source_stats, tables, issues)

    log.info(
        "Done! Loaded %d tables, %d work items, %d PRs, %d flagged load_issues.",
        len(tables),
        len(tables.get("work_item", [])),
        len(tables.get("pull_request", [])),
        len(issues),
    )


if __name__ == "__main__":
    main()
