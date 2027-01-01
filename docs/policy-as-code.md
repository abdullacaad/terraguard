# TerraGuard Policy-as-Code (Step 2)

This document describes the OPA/Rego policies, drift detection script, and verification workflow for TerraGuard Step 2.

## Policies (`policy/terraguard.rego`, package `main`)

All rules evaluate Terraform plan JSON (`terraform show -json`) for resources with `create` or `update` actions.

| Policy | Rule Summary |
| --- | --- |
| Public S3 | Denies `aws_s3_bucket` / `aws_s3_bucket_acl` with public ACLs (`public-read`, `public-read-write`, `authenticated-read`) and buckets without an `aws_s3_bucket_public_access_block` enabling all four flags. |
| Open SG Ingress | Denies `aws_security_group`, `aws_security_group_rule`, and `aws_vpc_security_group_ingress_rule` allowing ingress from `0.0.0.0/0`. |
| Encryption | Denies `aws_s3_bucket` without server-side encryption configuration and `aws_dynamodb_table` without `server_side_encryption.enabled = true`. |
| Required Tags | Denies core resources missing non-empty `Project`, `Environment`, or `ManagedBy` tags (checks merged `tags_all` + `tags`). |
| DynamoDB PITR | Denies `aws_dynamodb_table` without `point_in_time_recovery.enabled = true`. |
| SQS DLQ Redrive | Denies non-DLQ `aws_sqs_queue` resources without a `redrive_policy`. |
| Prod Log Retention | Denies `aws_cloudwatch_log_group` with `retention_in_days < 14` when detected as `prod`. |

## How to Run

### 1. Run Rego Unit Tests
```bash
conftest verify -p policy
# or:
opa test policy -v
```

### 2. Generate Plan JSON and Run Policy Check
```bash
terraform -chdir=environments/dev plan -out=reports/dev.tfplan
terraform -chdir=environments/dev show -json reports/dev.tfplan > reports/dev.plan.json
./scripts/policy_check.sh reports/dev.plan.json
```
`scripts/policy_check.sh` runs `conftest test`, and optionally `checkov` and `tflint` if installed (printing clear `SKIP` messages otherwise).

### 3. Run Drift Check
```bash
python3 scripts/drift_check.py --env dev
```
- Writes `reports/drift-<env>.json` and prints a human-readable summary.
- Exit codes: `0` = no drift, `2` = drift detected, `1` = error.

### 4. Run Python Unit Tests
```bash
pytest tests/test_drift_check.py
```

## Honest Limits

- **Cross-resource matching:** In Terraform plans for new resources whose `bucket` name is computed, matching `aws_s3_bucket` to `aws_s3_bucket_public_access_block` / encryption falls back to matching `name` and `module_address`.
- **Prod detection:** Environment detection relies on `tags.Environment`, `tags_all.Environment`, `input.variables.environment.value`, or `"prod"` in the resource name. If none of these are present, the prod log retention check will not trigger.
- **No runtime enforcement:** Conftest inspects the Terraform plan JSON, not live AWS/LocalStack API state. Out-of-band console/CLI changes are only caught by `scripts/drift_check.py`.
- **SQS DLQ detection:** Queues with `dlq` in their name or resource address are exempted from requiring a `redrive_policy`; this convention must be followed consistently.
- **Optional tools:** `checkov` and `tflint` are skipped gracefully when absent, so CI must ensure they are installed if strict enforcement is desired.
