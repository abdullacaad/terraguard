"""Unit tests for TerraGuard dashboard data and filter functions."""

from __future__ import annotations

import sys
from pathlib import Path

DASHBOARD_DIR = Path(__file__).resolve().parents[1]
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

from dashboard_app import (  # noqa: E402
    ENVIRONMENTS,
    build_resource_type_chart_df,
    compute_kpis,
    filter_policy_results,
    filter_resources,
    generate_drift_reports,
    generate_policy_results,
    generate_resources,
)


def test_generate_resources_is_deterministic() -> None:
    first = generate_resources(seed=42)
    second = generate_resources(seed=42)
    assert not first.empty
    assert first.equals(second)
    assert set(first["environment"].unique()) == set(ENVIRONMENTS)


def test_generate_resources_changes_with_seed() -> None:
    first = generate_resources(seed=42)
    second = generate_resources(seed=43)
    assert not first["resource_name"].equals(second["resource_name"])


def test_filter_resources_by_env_type_and_search() -> None:
    resources = generate_resources(seed=42)
    filtered = filter_resources(
        resources,
        environment="staging",
        resource_types=["aws_s3_bucket"],
        search_query="s3_bucket",
    )
    assert not filtered.empty
    assert set(filtered["environment"].unique()) == {"staging"}
    assert set(filtered["resource_type"].unique()) == {"aws_s3_bucket"}


def test_filter_policy_results_status_and_type() -> None:
    resources = generate_resources(seed=42)
    policies = generate_policy_results(resources, seed=42)

    failed = filter_policy_results(
        policies,
        environment="dev",
        resource_types=["aws_s3_bucket", "aws_security_group"],
        policy_status="fail",
    )
    assert set(failed["environment"].unique()).issubset({"dev"})
    assert set(failed["status"].unique()).issubset({"fail"})
    assert set(failed["resource_type"].unique()).issubset(
        {"aws_s3_bucket", "aws_security_group"}
    )


def test_compute_kpis_and_chart_dataframe() -> None:
    resources = generate_resources(seed=42)
    policies = generate_policy_results(resources, seed=42)
    drift = generate_drift_reports(resources, seed=42)

    env_res = filter_resources(resources, "prod")
    env_pol = filter_policy_results(policies, "prod", policy_status="all")
    kpis = compute_kpis(env_res, env_pol, drift["prod"])

    assert kpis["resources_count"] == len(env_res)
    assert 0.0 <= float(kpis["policy_pass_rate"]) <= 100.0
    assert kpis["open_findings"] == int((env_pol["status"] == "fail").sum())

    chart_df = build_resource_type_chart_df(resources, ["aws_vpc", "aws_s3_bucket"])
    assert list(chart_df.columns) == list(ENVIRONMENTS)
    assert set(chart_df.index) == {"aws_vpc", "aws_s3_bucket"}
