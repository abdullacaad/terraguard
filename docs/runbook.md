# TerraGuard Operations Runbook

This runbook covers routine local day-2 operations and first-line troubleshooting for TerraGuard. It is written for the Docker Compose / LocalStack development stack, not for production AWS operations.

## 1. Start and stop the stack

From the repository root, start or rebuild the services:

```bash
docker compose up --build -d
```

Follow startup logs:

```bash
docker compose logs -f
```

Inspect service state:

```bash
docker compose ps
```

Stop services without deleting persisted volumes:

```bash
docker compose down
```

Stop services and delete Compose-managed volumes:

```bash
docker compose down -v
```

**Warning:** `down -v` deletes persisted local data held in Compose volumes. Use it only when a clean reset is intended.

## 2. Health checks

### API

```bash
curl -i http://localhost:8000/health
```

Expect a successful HTTP response from the FastAPI health route. If it fails, inspect:

```bash
docker compose logs --tail=200 api
docker compose ps api
```

### Dashboard

Open:

```text
http://localhost:8501
```

Dashboard values are simulated. A populated dashboard is not proof that the API, queue, or infrastructure is healthy.

### Prometheus and Grafana

- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000`

Check Prometheus targets in its UI and inspect the service logs if targets are down:

```bash
docker compose logs --tail=200 prometheus grafana
```

### LocalStack

LocalStack endpoint:

```text
http://localhost:4566
```

Inspect its logs:

```bash
docker compose logs --tail=200 localstack
```

A running LocalStack container does not guarantee that every required AWS-style resource has been created.

## 3. Common failures

### 3.1 LocalStack queue is missing

**Symptoms:** Worker logs indicate that the expected queue cannot be found, or queue operations fail.

**Checks:**

```bash
docker compose ps localstack worker
docker compose logs --tail=200 localstack worker
```

Confirm that LocalStack is ready and that the queue-creation step or bootstrap configuration has run. In this project, the queue may need to be created separately; do not assume that starting the LocalStack container creates every resource.

**Recovery:**

1. Check the queue name and region expected by the worker.
2. Check the LocalStack endpoint and credentials in the Compose/environment configuration.
3. Create or bootstrap the queue using the project's configured AWS CLI / initialization procedure.
4. Restart the worker if it does not reconnect automatically:

   ```bash
   docker compose restart worker
   ```

5. Recheck worker logs.

The worker has a simulated fallback when the local queue is unavailable. Seeing fallback activity is not confirmation that queue-backed processing is working.

### 3.2 Port clash

**Symptoms:** Docker reports that a port is already allocated, or a service cannot bind to its host port.

**Checks:**

```bash
docker compose ps
```

On Windows PowerShell, identify the process listening on a port (replace `8000` as needed):

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen |
  Select-Object LocalAddress,LocalPort,OwningProcess
```

Then identify the process:

```powershell
Get-Process -Id <PID>
```

**Recovery:**

1. Stop the conflicting application if it is safe to do so, or change the host-side port mapping in the Compose file.
2. Recreate the affected service:

   ```bash
   docker compose up -d --force-recreate <service>
   ```

3. Verify the published port with `docker compose ps` and retry the health check.

Do not change container-internal ports unless the service configuration also requires it.

### 3.3 Policy failure

**Symptoms:** Conftest reports a denied or failing policy result.

**Checks:**

```bash
conftest verify --policy policy
```

Generate a fresh plan JSON for the intended environment, then test that file:

```bash
terraform -chdir=environments/dev plan -out=tfplan
terraform -chdir=environments/dev show -json tfplan > environments/dev/tfplan.json
conftest test environments/dev/tfplan.json --policy policy
```

**Recovery:**

1. Confirm that the plan JSON was generated from the correct environment and current code.
2. Read the failing policy name and resource path in the Conftest output.
3. Decide whether the Terraform change violates an intended guardrail or the policy needs a reviewed update.
4. Fix the infrastructure configuration or update the policy with a test demonstrating the intended rule.
5. Regenerate the plan JSON and rerun both policy verification and plan testing.

Do not bypass a failed policy merely to obtain a green pipeline.

### 3.4 Drift check exits with status 2

**Meaning:** The drift checker uses exit code `2` to indicate detected drift.

**Response:**

1. Preserve the command output and identify the affected environment/resources.
2. Confirm that the correct environment, state, credentials, and provider endpoint were selected.
3. Generate and inspect a fresh Terraform plan.
4. Determine whether the difference is an unintended out-of-band change, an expected manual change, or stale configuration/state.
5. Reconcile through reviewed Terraform code and a reviewed plan. Do not blindly apply changes to make the check pass.

Exit code `2` is an actionable drift signal, not by itself proof that the checker crashed.

### 3.5 CI is red

**Triage order:**

1. Open the failed GitHub Actions run and identify the first failing job and step.
2. Read the complete error around the first failure; later failures may be cascading.
3. Reproduce the command locally using the same working directory and, where practical, the same tool version.
4. Check formatting and Terraform validation before investigating downstream policy or integration failures.
5. For policy failures, inspect the exact plan JSON artifact and Conftest output.
6. For Python failures, run the smallest failing test, then the full test suite.
7. For dependency or runner failures, check pinned versions and workflow setup steps.
8. Commit a fix and rerun CI; do not mark a failing check as successful without resolving or documenting the cause.

A green workflow only confirms the checks configured in that workflow passed in its runner environment.

## 4. Terraform day-2 guidance

Use the environment directory that matches the intended target:

```bash
terraform -chdir=environments/dev init
terraform -chdir=environments/dev fmt -check
terraform -chdir=environments/dev validate
terraform -chdir=environments/dev plan
```

Repeat with `staging` or `prod` only when those environments are intentionally being inspected.

Before any apply:

- Confirm the selected environment and LocalStack/AWS endpoint.
- Confirm the Terraform workspace and backend/state location.
- Review the complete plan for replacement or deletion actions.
- Confirm credentials and account/region if using real AWS.
- Run policy checks against the generated plan JSON.
- Consider cost and blast radius, especially for managed services such as SNS and KMS.

The Makefile, when used, is authoritative for available target names and variable conventions. Check `make help` or inspect the Makefile rather than assuming a target exists.

## 5. Rollback notes

### Local application rollback

1. Stop the affected service or the whole stack.
2. Check out the last known-good commit or restore the last known-good local configuration.
3. Rebuild and restart:

   ```bash
   docker compose down
   docker compose up --build -d
   ```

4. Re-run health checks and inspect logs.

### Terraform rollback

Terraform does not provide a general-purpose transactional rollback. Do not attempt to “undo” infrastructure by blindly applying an old state or configuration.

1. Stop further changes and preserve the current plan, state, and logs.
2. Identify exactly which resources changed and whether data may have been modified or deleted.
3. Revert the relevant code change in version control if appropriate.
4. Create and review a new plan from the corrected configuration.
5. Run policy checks before applying any corrective plan.
6. For real AWS resources, follow the account's change-control and recovery procedures.

Do not delete or replace a Terraform state file as a rollback technique. State recovery must follow the backend's backup/versioning process.

## 6. Escalation checklist

Before escalating, collect:

- [ ] Repository commit SHA and branch.
- [ ] Environment (`dev`, `staging`, or `prod`) and LocalStack/AWS mode.
- [ ] Exact command and working directory used.
- [ ] Timestamp and timezone of the failure.
- [ ] `docker compose ps` output.
- [ ] Relevant service logs, with secrets and tokens redacted.
- [ ] Terraform plan output and policy result, if applicable.
- [ ] Drift-check output and exit code, if applicable.
- [ ] GitHub Actions run URL and failing job/step, if applicable.
- [ ] Recent configuration or dependency changes.
- [ ] Whether the issue is reproducible and the steps to reproduce it.

Never attach credentials, access keys, private keys, `.env` secrets, or unredacted state files to an issue or escalation message.

## 7. Operational caveats

- LocalStack is a local AWS-compatible emulator, not a substitute for validating behaviour in AWS.
- Dashboard data is simulated and should not be used for operational or business decisions.
- The worker's simulated fallback is not equivalent to a durable queue.
- Helm has not been verified against a running Kubernetes cluster.
- Local image builds do not imply that images have been pushed to a registry.
- Real AWS use can incur charges. SNS and KMS are examples of services that may add usage or key-related costs; check current pricing before provisioning.
