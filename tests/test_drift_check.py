#!/usr/bin/env python3
"""Unit tests for scripts.drift_check."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.drift_check import (
    EXIT_DRIFT,
    EXIT_ERROR,
    EXIT_NO_DRIFT,
    format_human_summary,
    map_terraform_exit_code,
    parse_plan,
    write_report,
)


def _rc(
    address: str,
    actions: list[str],
    rtype: str = "aws_s3_bucket",
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "address": address,
        "type": rtype,
        "change": {"actions": actions, "before": before, "after": after},
    }


def test_parse_plan_empty_has_no_drift() -> None:
    summary = parse_plan({})
    assert summary["has_drift"] is False
    assert summary["total_resources"] == 0
    assert summary["changed_resources"] == []


def test_parse_plan_noop_only_has_no_drift() -> None:
    plan = {"resource_changes": [_rc("aws_s3_bucket.a", ["no-op"])]}
    summary = parse_plan(plan)
    assert summary["has_drift"] is False
    assert summary["counts"]["no-op"] == 1
    assert summary["changed_resources"] == []


def test_parse_plan_counts_create() -> None:
    plan = {"resource_changes": [_rc("aws_s3_bucket.a", ["create"])]}
    summary = parse_plan(plan)
    assert summary["has_drift"] is True
    assert summary["counts"]["create"] == 1
    assert summary["changed_resources"][0]["classification"] == "create"


def test_parse_plan_counts_update() -> None:
    plan = {"resource_changes": [_rc("aws_dynamodb_table.t", ["update"], rtype="aws_dynamodb_table")]}
    summary = parse_plan(plan)
    assert summary["has_drift"] is True
    assert summary["counts"]["update"] == 1


def test_parse_plan_counts_delete() -> None:
    plan = {"resource_changes": [_rc("aws_sqs_queue.q", ["delete"], rtype="aws_sqs_queue")]}
    summary = parse_plan(plan)
    assert summary["has_drift"] is True
    assert summary["counts"]["delete"] == 1


def test_parse_plan_counts_replace() -> None:
    plan = {"resource_changes": [_rc("aws_security_group.sg", ["delete", "create"], rtype="aws_security_group")]}
    summary = parse_plan(plan)
    assert summary["has_drift"] is True
    assert summary["counts"]["replace"] == 1
    assert summary["changed_resources"][0]["classification"] == "replace"


def test_parse_plan_mixed_actions() -> None:
    plan = {
        "resource_changes": [
            _rc("r1", ["create"]),
            _rc("r2", ["update"]),
            _rc("r3", ["delete"]),
            _rc("r4", ["no-op"]),
        ]
    }
    summary = parse_plan(plan)
    assert summary["total_resources"] == 4
    assert summary["counts"] == {"create": 1, "update": 1, "delete": 1, "replace": 0, "no-op": 1}
    assert len(summary["changed_resources"]) == 3


def test_parse_plan_detects_tag_changes() -> None:
    before = {"tags": {"Project": "TerraGuard", "Environment": "dev"}}
    after = {"tags": {"Project": "TerraGuard", "Environment": "staging", "ManagedBy": "Terraform"}}
    plan = {"resource_changes": [_rc("aws_s3_bucket.app", ["update"], before=before, after=after)]}
    summary = parse_plan(plan)
    tag_changes = summary["changed_resources"][0]["tag_changes"]
    assert tag_changes == {
        "Environment": {"before": "dev", "after": "staging"},
        "ManagedBy": {"before": None, "after": "Terraform"},
    }


def test_parse_plan_detects_removed_tag() -> None:
    before = {"tags": {"Project": "TerraGuard", "Owner": "platform"}}
    after = {"tags": {"Project": "TerraGuard"}}
    plan = {"resource_changes": [_rc("aws_s3_bucket.app", ["update"], before=before, after=after)]}
    tag_changes = summary["changed_resources"][0]["tag_changes"] if (summary := parse_plan(plan)) else {}
    assert tag_changes == {"Owner": {"before": "platform", "after": None}}


@pytest.mark.parametrize(
    ("tf_code", "expected"),
    [
        (0, EXIT_NO_DRIFT),
        (2, EXIT_DRIFT),
        (1, EXIT_ERROR),
        (137, EXIT_ERROR),
    ],
)
def test_map_terraform_exit_code(tf_code: int, expected: int) -> None:
    assert map_terraform_exit_code(tf_code) == expected


def test_format_human_summary_includes_status_and_address() -> None:
    plan = {"resource_changes": [_rc("aws_s3_bucket.app", ["update"], before={"tags": {"Environment": "dev"}}, after={"tags": {"Environment": "prod"}})]}
    text = format_human_summary("prod", parse_plan(plan))
    assert "DRIFT DETECTED" in text
    assert "aws_s3_bucket.app" in text
    assert "Environment" in text


def test_write_report_creates_json_file(tmp_path: Path) -> None:
    summary = parse_plan({"resource_changes": [_rc("aws_s3_bucket.a", ["no-op"])]})
    report_path = write_report("dev", summary, tmp_path)
    assert report_path == tmp_path / "drift-dev.json"
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["environment"] == "dev"
    assert data["has_drift"] is False
    assert "timestamp" in data
