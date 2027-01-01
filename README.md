# TerraGuard

A local-first, multi-environment Terraform platform with policy-as-code, drift detection, and an operational dashboard.

## Project status

This repository is an educational and portfolio-oriented infrastructure project. It is designed to run locally, with optional LocalStack-backed AWS-style resources. It is not a production AWS deployment.

## Architecture

```mermaid
flowchart TB
    subgraph Environments
      DEV[dev]
      STG[staging]
      PROD[prod]
    end

    subgraph Terraform
      NET[network module]
      APP[app module]
      OBS[observability module]
      PLAN[Terraform plan]
    end

    subgraph Policy and drift
      GATE[OPA policy gate / Conftest]
      DRIFT[Drift check]
    end

    subgraph Runtime
      LS[LocalStack]
      AWS[AWS-style resources]
      API[FastAPI API :8000]
      WORKER[Worker]
      DASH[Dashboard :8501]
      PROM[Prometheus :9090]
      GRAF[Grafana :3000]
    end

    CI[GitHub Actions]

    DEV --> NET
    STG --> NET
    PROD --> NET
    NET --> APP
    APP --> OBS
    NET --> PLAN
    APP --> PLAN
    OBS --> PLAN
    PLAN --> GATE
    GATE -->|allow| LS
    GATE -->|allow| AWS
    PLAN --> DRIFT
    LS --> API
    LS --> WORKER
    API --> PROM
    WORKER --> PROM
    PROM --> GRAF
    API --> DASH
    WORKER --> DASH
    CI --> PLAN
    CI --> GATE
    CI --> DRIFT
```

The environment configurations select and compose reusable Terraform modules. Plans pass through policy checks before they are treated as eligible for deployment. Local development can target LocalStack; an AWS-style configuration is provided as an infrastructure pattern, not proof of a deployed AWS environment.

## Features

- Separate `dev`, `staging`, and `prod` Terraform environment configurations.
- Reusable `network`, `app`, and `observability` Terraform modules.
- LocalStack toggle for local AWS-compatible development.
- OPA policy-as-code checks using Conftest.
- Terraform plan JSON policy validation.
- Python drift-check utility.
- FastAPI service with a health endpoint.
- Worker service with a simulated fallback when its local queue is unavailable.
- Prometheus and Grafana observability services.
- Dashboard for inspecting local platform status and simulated operational data.
- Automated validation through GitHub Actions.
- Tests and infrastructure checks intended to run locally.

## Repository layout

```text
.
├── environments/
│   ├── dev/
│   ├── staging/
│   └── prod/
├── modules/
│   ├── network/
│   ├── app/
│   └── observability/
├── policy/
│   └── ...
├── scripts/
│   └── drift_check.py
├── services/
│   ├── api/
│   ├── worker/
│   └── dashboard/
├── tests/
├── docs/
│   ├── runbook.md
│   └── screenshots/
│       └── dashboard.png
├── docker-compose.yml
└── .github/
    └── workflows/
```

The tree is a high-level guide; individual files may vary as the project evolves.

## Prerequisites

- Docker Engine and Docker Compose plugin.
- Terraform.
- Python 3.10+ (use the version declared by the project if one is pinned).
- `pytest`.
- `conftest` (Conftest) and OPA-compatible policy tooling.
- Helm and Checkov for the optional checks described below.

## Quickstart

From the repository root:

```bash
docker compose up --build
```

The local stack is expected to expose these endpoints:

| Component | URL | Purpose |
|---|---|---|
| API | http://localhost:8000 | FastAPI service |
| Dashboard | http://localhost:8501 | Operational dashboard |
| Prometheus | http://localhost:9090 | Metrics and targets |
| Grafana | http://localhost:3000 | Metrics visualisation |
| LocalStack | http://localhost:4566 | Local AWS-compatible endpoint |

Check the API:

```bash
curl http://localhost:8000/health
```

Stop the stack:

```bash
docker compose down
```

To remove local Compose volumes as well (destructive to persisted local service data):

```bash
docker compose down -v
```

## Terraform usage

Run Terraform from the relevant environment directory. The environment directories are `environments/dev`, `environments/staging`, and `environments/prod`.

Typical direct workflow:

```bash
cd environments/dev
terraform init
terraform fmt -check
terraform validate
terraform plan
```

Repeat from `environments/staging` or `environments/prod` to inspect those environments. Review the environment's variables and backend/provider configuration before planning or applying.

### Make targets

If the repository Makefile exposes the conventional targets below, use the environment selector as shown:

```bash
make init ENV=dev
make fmt
make validate ENV=dev
make plan ENV=dev
```

The same `ENV` selector can be used with `staging` and `prod`. The Makefile is the source of truth for available targets and defaults; inspect `make help` or the Makefile before relying on a target name. Do not run `apply` or `destroy` against a real account without reviewing the plan and confirming the provider/backend configuration.

### LocalStack toggle

The environment configurations include a LocalStack toggle. Set it using the variable name and value documented by the selected environment's Terraform variables or `.env.example`; do not assume a toggle name across environments. When enabled and correctly configured, the provider targets the local LocalStack endpoint rather than a real AWS account. Verify the endpoint and credentials in the active environment before running Terraform.

## Policy-as-code

Policies are maintained under `policy/`. Run Conftest against the Terraform plan JSON generated for the environment being checked.

A typical sequence is:

```bash
cd environments/dev
terraform plan -out=tfplan
terraform show -json tfplan > tfplan.json
cd ../..
conftest verify --policy policy
conftest test environments/dev/tfplan.json --policy policy
```

Use the exact policy directory and input conventions present in the repository. If the policy suite expects a different plan JSON location, pass that generated file instead. `conftest verify` validates policy tests; `conftest test` evaluates the supplied input against the policies. A successful policy result is a gate result, not a guarantee that a deployment is safe or operationally correct.

## Drift detection

The drift utility is:

```text
scripts/drift_check.py
```

Run it with the arguments supported by the checked-in script, for example:

```bash
python scripts/drift_check.py --help
```

Then run the documented invocation for the selected environment. The checker uses an exit status of `2` to signal detected drift; treat that as an actionable difference requiring investigation, not as a generic tool crash. Review the plan/state and the environment configuration before deciding whether to reconcile infrastructure or update code.

## Testing and validation

Run the checks supported by your local toolchain:

```bash
pytest -q tests/
conftest verify --policy policy
terraform -chdir=environments/dev validate
terraform -chdir=environments/staging validate
terraform -chdir=environments/prod validate
helm lint charts/terraguard
checkov -d .
```

Adjust the Helm chart path to the chart actually present in the repository. If no chart exists at the example path, do not interpret that command as a passing or failing project check; locate the checked-in chart first.

These commands are local verification instructions. Test counts, pass totals, and tool output depend on the checked-out revision and local tool versions; no fixed test count is claimed here. Terraform validation does not prove a real cloud deployment, and Helm lint does not prove that a chart works on a Kubernetes cluster.

## Continuous integration

GitHub Actions runs the repository's configured automated checks on supported pushes and pull requests. The workflow is intended to catch regressions in code, tests, Terraform formatting/validation, and policy checks where configured. The exact jobs and triggers are defined in `.github/workflows/`; consult that workflow for the authoritative list. A green CI run is evidence that the configured checks passed in the runner environment, not evidence of a successful production deployment.

## Dashboard screenshot

The expected screenshot reference is:

`docs/screenshots/dashboard.png`

**Caption:** Dashboard preview showing simulated operational data for demonstration. Values are illustrative and must not be interpreted as live production telemetry.

If the screenshot file is not present in the repository, add a real screenshot at that path before relying on the image reference.

## Limitations and honest scope

- **LocalStack is not real AWS.** It provides a local AWS-compatible development surface; service behaviour and coverage can differ from AWS.
- **Dashboard data is simulated.** Dashboard metrics and workflow examples are illustrative, not live customer or production measurements.
- **Worker fallback is simulated.** If the expected local queue is unavailable, the worker can use a simulated fallback. This does not demonstrate a fully provisioned, durable production queue.
- **Helm is not cluster-verified.** A chart lint check, where available, does not establish that the chart has been installed and tested on a Kubernetes cluster.
- **Container images are not pushed.** The local workflow builds images as needed; it does not publish them to a registry.
- **Real AWS costs apply.** Enabling services such as SNS and KMS in a real AWS account can incur charges, including usage, request, key, and regional costs. Review current AWS pricing and configure budgets before deployment.
- **No production guarantee.** Security, IAM, networking, backups, scaling, disaster recovery, and operational controls require environment-specific review before real deployment.

## Roadmap

- Replace simulated dashboard and worker paths with fully integrated queue-backed telemetry.
- Add integration tests against a disposable Kubernetes cluster.
- Add image publishing with provenance and vulnerability scanning.
- Expand policy coverage for IAM, encryption, networking, and data protection.
- Add authenticated dashboard access and production-grade secrets management.
- Add real-cloud deployment validation with explicit cost and safety controls.

## Attribution

Built with AI assistance, directed and verified by **Muhammad Abdullah Saad**.
