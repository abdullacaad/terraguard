# CI/CD

## ci.yml (push and pull request to main)
| Job | What runs |
|---|---|
| python | ruff, pytest (tests, api, worker) |
| terraform | fmt check, `init -backend=false`, validate for dev/staging/prod |
| policy | `conftest verify -p policy` (Rego unit tests) |
| security | checkov (`.checkov.yaml`), `tflint --recursive` |
| helm | lint and template with dev and prod values |
| docker | `docker compose build api worker` |

`permissions: contents: read`, no repository secrets, nothing is pushed or deployed.

## drift.yml (manual and Mondays 03:00 UTC)
Runs `drift_check.py --help`, then `terraform plan` against a temporary LocalStack 4.14.0
and uploads the output as an artifact per environment.

**It does not detect drift.** LocalStack starts empty and there is no saved state, so the
plan only shows that the configuration can be planned. Real drift detection needs
persistent state and a long-lived target.

## Limits
- `conftest verify` tests the policies. It does not evaluate your Terraform plan against them.
- Conftest 0.71.1 expects Rego v1 syntax by default.
- Actions are pinned to major tags, which can move. Pin commit SHAs for stronger supply-chain safety.
- AWS and a real Kubernetes cluster have not been verified.
