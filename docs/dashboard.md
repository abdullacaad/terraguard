# TerraGuard Infrastructure & Policy Dashboard

`dashboard/dashboard_app.py` is a dark-themed Streamlit console for visualizing TerraGuard multi-environment infrastructure inventory (`dev`, `staging`, `prod`), OPA policy evaluation results, and drift detection summaries.

## Simulated Data Honesty

All resources, policy evaluations, and drift reports displayed by this dashboard are **deterministically simulated in Python** from an integer seed (`DEFAULT_SEED = 42`). The UI displays an explicit banner stating that data is simulated/demo only. It does **not** connect to AWS, read Terraform state, or claim live cloud telemetry.

## Run Locally

```bash
cd dashboard
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run dashboard_app.py
```

The app starts on `http://localhost:8501`.

## Run Tests

The UI code is guarded behind `main()` / `if __name__ == "__main__":`, so pytest can safely import the data generation and filtering helpers without launching Streamlit:

```bash
pytest dashboard/tests/test_dashboard_data.py -v
```

## Run with Docker

```bash
docker build -t terraguard-dashboard:local ./dashboard
docker run --rm -p 8501:8501 terraguard-dashboard:local
```

The container runs as the non-root `terraguard` user and exposes a healthcheck against `/_stcore/health`.

## Wiring to Real Plan / Policy JSON Later

To replace the simulated generators without changing the UI layout or filter logic:

1. Replace `generate_resources()` with a loader that parses `terraform show -json <plan.bin>` output into the same DataFrame columns (`environment`, `resource_type`, `resource_name`, `address`, `module`, `region`, `owner`, `state`).
2. Replace `generate_policy_results()` with a parser for OPA/Conftest JSON output (`rule`, `resource`, `status`, `severity`, `environment`, `resource_type`).
3. Replace `generate_drift_reports()` with output from `scripts/drift_check.py` (or an HTTP call to `services/api`) returning `DriftReport` records.
