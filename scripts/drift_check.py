#!/usr/bin/env python3
"""Detect Terraform drift for a target environment and write a JSON report.

Exit codes:
    0 - no drift detected
    2 - drift detected
    1 - error (terraform failure, invalid JSON, bad arguments)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EXIT_NO_DRIFT = 0
EXIT_ERROR = 1
EXIT_DRIFT = 2


def map_terraform_exit_code(returncode: int) -> int:
    """Map `terraform plan -detailed-exitcode` return code to script exit code."""
    if returncode == 0:
        return EXIT_NO_DRIFT
    if returncode == 2:
        return EXIT_DRIFT
    return EXIT_ERROR


def _extract_tag_changes(before: dict[str, Any] | None, after: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Return tag keys that were added, removed, or modified."""
    before_tags = (before or {}).get("tags") or {}
    after_tags = (after or {}).get("tags") or {}
    changes: dict[str, dict[str, Any]] = {}
    for key in sorted(set(before_tags) | set(after_tags)):
        old_val = before_tags.get(key)
        new_val = after_tags.get(key)
        if old_val != new_val:
            changes[key] = {"before": old_val, "after": new_val}
    return changes


def _classify_actions(actions: list[str]) -> str:
    """Normalize Terraform change.actions into a single summary bucket."""
    if not actions or actions == ["no-op"]:
        return "no-op"
    if "create" in actions and "delete" in actions:
        return "replace"
    if "create" in actions:
        return "create"
    if "delete" in actions:
        return "delete"
    if "update" in actions:
        return "update"
    return "no-op"


def parse_plan(plan_json: dict[str, Any]) -> dict[str, Any]:
    """Parse a `terraform show -json` plan document into a structured summary."""
    counts = {"create": 0, "update": 0, "delete": 0, "replace": 0, "no-op": 0}
    changed_resources: list[dict[str, Any]] = []

    for rc in plan_json.get("resource_changes", []):
        change = rc.get("change") or {}
        actions = change.get("actions") or []
        bucket = _classify_actions(actions)
        counts[bucket] += 1

        if bucket == "no-op":
            continue

        tag_changes = _extract_tag_changes(change.get("before"), change.get("after"))
        changed_resources.append(
            {
                "address": rc.get("address", ""),
                "type": rc.get("type", ""),
                "actions": actions,
                "classification": bucket,
                "tag_changes": tag_changes,
            }
        )

    has_drift = (counts["create"] + counts["update"] + counts["delete"] + counts["replace"]) > 0
    return {
        "has_drift": has_drift,
        "counts": counts,
        "total_resources": sum(counts.values()),
        "changed_resources": changed_resources,
    }


def format_human_summary(env: str, summary: dict[str, Any]) -> str:
    """Render a concise human-readable drift summary."""
    counts = summary["counts"]
    status = "DRIFT DETECTED" if summary["has_drift"] else "NO DRIFT"
    lines = [
        f"TerraGuard Drift Check [{env}]: {status}",
        (
            f"  create={counts['create']} update={counts['update']} "
            f"delete={counts['delete']} replace={counts['replace']} "
            f"no-op={counts['no-op']}"
        ),
    ]
    for item in summary["changed_resources"]:
        tag_note = f" (tag changes: {', '.join(item['tag_changes'])})" if item["tag_changes"] else ""
        lines.append(f"  - [{item['classification']}] {item['address']}{tag_note}")
    return "\n".join(lines)


def write_report(env: str, summary: dict[str, Any], report_dir: Path) -> Path:
    """Write drift report JSON to `<report_dir>/drift-<env>.json`."""
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"drift-{env}.json"
    payload = {
        "environment": env,
        "timestamp": datetime.now(UTC).isoformat(),
        **summary,
    }
    report_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return report_path


def run_drift_check(
    env: str,
    env_dir: Path,
    report_dir: Path,
    plan_file: Path | None = None,
) -> int:
    """Execute `terraform plan -detailed-exitcode -out` and `terraform show -json`."""
    tfplan = plan_file or (report_dir / f"{env}.tfplan")
    report_dir.mkdir(parents=True, exist_ok=True)

    plan_cmd = [
        "terraform",
        f"-chdir={env_dir}",
        "plan",
        "-detailed-exitcode",
        "-input=false",
        f"-out={tfplan.resolve()}",
    ]
    try:
        plan_proc = subprocess.run(plan_cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        print("Error: terraform binary not found on PATH", file=sys.stderr)
        return EXIT_ERROR

    exit_code = map_terraform_exit_code(plan_proc.returncode)
    if exit_code == EXIT_ERROR:
        print(plan_proc.stderr or plan_proc.stdout, file=sys.stderr)
        return EXIT_ERROR

    show_cmd = ["terraform", f"-chdir={env_dir}", "show", "-json", str(tfplan.resolve())]
    show_proc = subprocess.run(show_cmd, capture_output=True, text=True, check=False)
    if show_proc.returncode != 0:
        print(show_proc.stderr or show_proc.stdout, file=sys.stderr)
        return EXIT_ERROR

    try:
        plan_json = json.loads(show_proc.stdout)
    except json.JSONDecodeError as exc:
        print(f"Error parsing terraform plan JSON: {exc}", file=sys.stderr)
        return EXIT_ERROR

    summary = parse_plan(plan_json)
    report_path = write_report(env, summary, report_dir)
    print(format_human_summary(env, summary))
    print(f"Report written to {report_path}")
    return EXIT_DRIFT if summary["has_drift"] else EXIT_NO_DRIFT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run TerraGuard drift check for an environment.")
    parser.add_argument("--env", required=True, help="Environment name (e.g., dev, staging, prod)")
    parser.add_argument(
        "--env-dir",
        type=Path,
        default=None,
        help="Path to Terraform environment directory (default: environments/<env>)",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=Path("reports"),
        help="Directory to write drift-<env>.json (default: reports)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    env_dir = args.env_dir or Path("environments") / args.env
    if not env_dir.is_dir():
        print(f"Error: environment directory not found: {env_dir}", file=sys.stderr)
        return EXIT_ERROR
    return run_drift_check(env=args.env, env_dir=env_dir, report_dir=args.report_dir)


if __name__ == "__main__":
    raise SystemExit(main())
