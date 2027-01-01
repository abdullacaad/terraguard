"""TerraGuard Infrastructure & Policy Dashboard (Step 5).

Simulated/demo Streamlit console for inspecting multi-environment Terraform
resource inventory, OPA policy evaluation results, and drift status.
All data is deterministically generated in-memory and is NOT live AWS data.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Final

import pandas as pd

ENVIRONMENTS: Final[tuple[str, ...]] = ("dev", "staging", "prod")
RESOURCE_TYPES: Final[tuple[str, ...]] = (
    "aws_vpc",
    "aws_subnet",
    "aws_security_group",
    "aws_eks_cluster",
    "aws_rds_instance",
    "aws_s3_bucket",
    "aws_iam_role",
    "aws_kms_key",
)
SEVERITIES: Final[tuple[str, ...]] = ("critical", "high", "medium", "low")
POLICY_STATUSES: Final[tuple[str, ...]] = ("pass", "fail")
DEFAULT_SEED: Final[int] = 42


@dataclass(frozen=True)
class DriftReport:
    """Simulated drift check summary for a single environment."""

    environment: str
    last_check_utc: str
    has_drift: bool
    changed_resources: tuple[str, ...]


def _stable_int(seed: int, *parts: str) -> int:
    """Return a deterministic non-negative integer from seed and text parts."""
    digest = hashlib.sha256(":".join((str(seed), *parts)).encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def generate_resources(seed: int = DEFAULT_SEED) -> pd.DataFrame:
    """Generate deterministic simulated Terraform resources across environments."""
    env_multiplier = {"dev": 1, "staging": 2, "prod": 3}
    base_counts = {
        "aws_vpc": 1,
        "aws_subnet": 2,
        "aws_security_group": 2,
        "aws_eks_cluster": 1,
        "aws_rds_instance": 1,
        "aws_s3_bucket": 2,
        "aws_iam_role": 2,
        "aws_kms_key": 1,
    }
    regions = {"dev": "us-east-1", "staging": "us-east-1", "prod": "us-west-2"}
    modules = {
        "aws_vpc": "modules/network",
        "aws_subnet": "modules/network",
        "aws_security_group": "modules/security",
        "aws_eks_cluster": "modules/compute",
        "aws_rds_instance": "modules/database",
        "aws_s3_bucket": "modules/storage",
        "aws_iam_role": "modules/iam",
        "aws_kms_key": "modules/security",
    }

    rows: list[dict[str, str]] = []
    for env in ENVIRONMENTS:
        mult = env_multiplier[env]
        for rtype in RESOURCE_TYPES:
            count = base_counts[rtype] + (mult - 1)
            short = rtype.removeprefix("aws_")
            for idx in range(1, count + 1):
                suffix = f"{_stable_int(seed, env, rtype, str(idx)) % 1000:03d}"
                name = f"tg-{env}-{short}-{idx:02d}-{suffix}"
                state = (
                    "drifted"
                    if _stable_int(seed, "drift", env, name) % 13 == 0
                    else "in_sync"
                )
                owner = "platform" if rtype in {"aws_vpc", "aws_eks_cluster", "aws_iam_role"} else "app-sec"
                rows.append(
                    {
                        "environment": env,
                        "resource_type": rtype,
                        "resource_name": name,
                        "address": f"{rtype}.{name}",
                        "module": modules[rtype],
                        "region": regions[env],
                        "owner": owner,
                        "state": state,
                    }
                )
    return pd.DataFrame(rows)


def generate_policy_results(
    resources_df: pd.DataFrame,
    seed: int = DEFAULT_SEED,
) -> pd.DataFrame:
    """Generate deterministic simulated OPA policy evaluation results."""
    rules: tuple[tuple[str, str, tuple[str, ...]], ...] = (
        ("deny_public_s3", "high", ("aws_s3_bucket",)),
        ("require_s3_encryption", "critical", ("aws_s3_bucket",)),
        ("require_rds_backup", "high", ("aws_rds_instance",)),
        ("deny_open_ingress_0_0_0_0", "critical", ("aws_security_group",)),
        ("require_kms_rotation", "medium", ("aws_kms_key",)),
        ("require_iam_least_privilege", "high", ("aws_iam_role",)),
        ("require_eks_private_endpoint", "medium", ("aws_eks_cluster",)),
        ("require_mandatory_tags", "low", RESOURCE_TYPES),
    )

    rows: list[dict[str, str]] = []
    for row in resources_df.itertuples(index=False):
        for rule_name, severity, applicable_types in rules:
            if row.resource_type not in applicable_types:
                continue
            roll = _stable_int(seed, "policy", row.environment, rule_name, row.address) % 10
            # Keep prod stricter, dev slightly noisier
            fail_threshold = {"dev": 3, "staging": 2, "prod": 1}[row.environment]
            status = "fail" if roll < fail_threshold else "pass"
            rows.append(
                {
                    "environment": row.environment,
                    "resource_type": row.resource_type,
                    "rule": rule_name,
                    "resource": row.address,
                    "status": status,
                    "severity": severity,
                }
            )
    return pd.DataFrame(rows)


def generate_drift_reports(
    resources_df: pd.DataFrame,
    seed: int = DEFAULT_SEED,
) -> dict[str, DriftReport]:
    """Build deterministic simulated drift reports keyed by environment."""
    base_time = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
    reports: dict[str, DriftReport] = {}
    for offset, env in enumerate(ENVIRONMENTS):
        env_df = resources_df[resources_df["environment"] == env]
        drifted = tuple(
            sorted(env_df.loc[env_df["state"] == "drifted", "address"].tolist())
        )
        minutes_ago = (_stable_int(seed, "ts", env) % 45) + 5 + (offset * 7)
        ts = (base_time - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M UTC")
        reports[env] = DriftReport(
            environment=env,
            last_check_utc=ts,
            has_drift=bool(drifted),
            changed_resources=drifted,
        )
    return reports


def filter_resources(
    resources_df: pd.DataFrame,
    environment: str,
    resource_types: list[str] | None = None,
    search_query: str = "",
) -> pd.DataFrame:
    """Filter resources by environment, resource types, and free-text search."""
    df = resources_df[resources_df["environment"] == environment].copy()
    if resource_types:
        df = df[df["resource_type"].isin(resource_types)]
    query = search_query.strip().lower()
    if query:
        mask = (
            df["resource_name"].str.lower().str.contains(query, regex=False)
            | df["resource_type"].str.lower().str.contains(query, regex=False)
            | df["module"].str.lower().str.contains(query, regex=False)
            | df["address"].str.lower().str.contains(query, regex=False)
        )
        df = df[mask]
    return df.reset_index(drop=True)


def filter_policy_results(
    policy_df: pd.DataFrame,
    environment: str,
    resource_types: list[str] | None = None,
    policy_status: str = "all",
) -> pd.DataFrame:
    """Filter policy evaluation rows by environment, resource type, and status."""
    df = policy_df[policy_df["environment"] == environment].copy()
    if resource_types:
        df = df[df["resource_type"].isin(resource_types)]
    if policy_status in POLICY_STATUSES:
        df = df[df["status"] == policy_status]
    return df.reset_index(drop=True)


def compute_kpis(
    resources_df: pd.DataFrame,
    policy_df: pd.DataFrame,
    drift_report: DriftReport,
) -> dict[str, int | float | str]:
    """Compute top-level KPI metrics from filtered DataFrames and drift report."""
    total_resources = int(len(resources_df))
    total_checks = int(len(policy_df))
    passed_checks = int((policy_df["status"] == "pass").sum()) if total_checks else 0
    open_findings = int((policy_df["status"] == "fail").sum()) if total_checks else 0
    pass_rate = round((passed_checks / total_checks) * 100.0, 1) if total_checks else 0.0
    drift_label = (
        f"Drift ({len(drift_report.changed_resources)})"
        if drift_report.has_drift
        else "In Sync"
    )
    return {
        "resources_count": total_resources,
        "policy_pass_rate": pass_rate,
        "drift_status": drift_label,
        "open_findings": open_findings,
    }


def build_resource_type_chart_df(
    resources_df: pd.DataFrame,
    resource_types: list[str] | None = None,
) -> pd.DataFrame:
    """Aggregate resource counts by type and environment for bar-chart display."""
    df = resources_df.copy()
    if resource_types:
        df = df[df["resource_type"].isin(resource_types)]
    if df.empty:
        return pd.DataFrame(index=pd.Index([], name="resource_type"))
    pivoted = (
        df.groupby(["resource_type", "environment"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=list(ENVIRONMENTS), fill_value=0)
    )
    return pivoted


def main() -> None:
    """Render the TerraGuard Infrastructure & Policy Streamlit dashboard."""
    import streamlit as st

    st.set_page_config(
        page_title="TerraGuard Infra & Policy Console",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    if "data_seed" not in st.session_state:
        st.session_state["data_seed"] = DEFAULT_SEED

    st.sidebar.title("TerraGuard Controls")
    selected_env = st.sidebar.selectbox(
        "Environment",
        options=list(ENVIRONMENTS),
        index=0,
    )
    selected_types = st.sidebar.multiselect(
        "Resource Type",
        options=list(RESOURCE_TYPES),
        default=list(RESOURCE_TYPES),
    )
    selected_status = st.sidebar.selectbox(
        "Policy Status",
        options=["all", "pass", "fail"],
        index=0,
    )
    if st.sidebar.button("Refresh Simulated Data", use_container_width=True):
        st.session_state["data_seed"] = int(st.session_state["data_seed"]) + 1

    seed = int(st.session_state["data_seed"])
    all_resources = generate_resources(seed=seed)
    all_policies = generate_policy_results(all_resources, seed=seed)
    drift_reports = generate_drift_reports(all_resources, seed=seed)

    filtered_resources = filter_resources(all_resources, selected_env, selected_types)
    filtered_policies = filter_policy_results(
        all_policies,
        selected_env,
        selected_types,
        selected_status,
    )
    env_policies_unfiltered_status = filter_policy_results(
        all_policies,
        selected_env,
        selected_types,
        "all",
    )
    drift_report = drift_reports[selected_env]
    kpis = compute_kpis(filtered_resources, env_policies_unfiltered_status, drift_report)

    st.title("TerraGuard — Infrastructure & Policy Console")
    st.warning(
        "SIMULATED / DEMO DATA ONLY — Seeded locally in Python (no live AWS, "
        f"Terraform Cloud, or backend API calls). Active seed: `{seed}`."
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(f"Resources ({selected_env})", kpis["resources_count"])
    col2.metric("Policy Pass Rate", f"{kpis['policy_pass_rate']}%")
    col3.metric("Drift Status", str(kpis["drift_status"]))
    col4.metric("Open Findings", kpis["open_findings"])

    st.subheader("Resources by Type per Environment")
    chart_df = build_resource_type_chart_df(all_resources, selected_types)
    if chart_df.empty:
        st.info("Select at least one resource type in the sidebar to render the chart.")
    else:
        st.bar_chart(chart_df, height=300)

    left_col, right_col = st.columns([2, 1])

    with left_col:
        st.subheader(f"OPA Policy Results — {selected_env}")
        st.dataframe(
            filtered_policies[["rule", "resource", "status", "severity"]],
            use_container_width=True,
            hide_index=True,
        )

    with right_col:
        st.subheader(f"Drift Panel — {selected_env}")
        st.caption(f"Last simulated check: {drift_report.last_check_utc}")
        if drift_report.has_drift:
            st.error(f"{len(drift_report.changed_resources)} changed resource(s) detected.")
            for addr in drift_report.changed_resources:
                st.code(addr, language="text")
        else:
            st.success("No configuration drift detected in this environment.")

    st.subheader(f"Resource Inventory — {selected_env}")
    search_query = st.text_input(
        "Search inventory (name, type, module, or address)",
        value="",
        placeholder="e.g. s3_bucket or modules/network",
    )
    searched_resources = filter_resources(
        all_resources,
        selected_env,
        selected_types,
        search_query=search_query,
    )
    st.dataframe(
        searched_resources[
            ["resource_type", "resource_name", "module", "region", "owner", "state"]
        ],
        use_container_width=True,
        hide_index=True,
    )


if __name__ == "__main__":
    main()
