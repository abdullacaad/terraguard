# TerraGuard Step 3 — local application runtime

This step adds the FastAPI service, SQS-polling worker, LocalStack, Prometheus,
and Grafana. It is intended for a local development environment.

## Prerequisites

- Docker Engine and the Docker Compose v2 plugin
- A working internet connection for the first image builds/pulls

Copy `.env.example` to `.env` if you want to override the defaults:

```bash
cp .env.example .env
docker compose up --build -d
```

Check status and logs:

```bash
docker compose ps
docker compose logs -f api worker
```

Stop the stack:

```bash
docker compose down
```

To also remove LocalStack's ephemeral container state, use `docker compose down -v`.
No persistent data volume is configured by this step.

## Endpoints

| Service | Local URL | Purpose |
|---|---|---|
| API health | http://localhost:8000/health | Liveness response |
| API readiness | http://localhost:8000/ready | Readiness response |
| API environment | http://localhost:8000/env | Environment, version, uptime |
| API metrics | http://localhost:8000/metrics | Prometheus exposition |
| Worker metrics | http://localhost:9101/metrics | Worker counters and gauges |
| Prometheus | http://localhost:9090 | Scrape status and PromQL |
| Grafana | http://localhost:3000 | Provisioned TerraGuard dashboard |
| LocalStack edge | http://localhost:4566 | Local AWS-compatible endpoint |

Grafana's local-only default login is `admin` / `admin`. Do not expose this
configuration to a network or use it outside an isolated development machine.

## SQS behavior and honest limitations

The worker attempts to resolve the `terraguard-events` SQS queue through
LocalStack at `http://localstack:4566`. If the endpoint or queue is unavailable
during startup, it logs a warning and switches to a small in-memory **simulated**
queue. This fallback is deliberately visible in the logs and in the
`terraguard_worker_simulated_queue_active` metric.

The fallback queue is not durable, is not shared across replicas, and is not
SQS. Its `terraguard_worker_queue_depth_simulated` gauge is only the depth of
that in-memory demo queue; it must not be interpreted as real SQS depth. The
compose file starts LocalStack but does not create the queue or seed messages.
For an SQS-backed run, create the queue from the LocalStack container:

```bash
docker compose exec localstack awslocal sqs create-queue   --queue-name terraguard-events
```

Then restart the worker so its startup connection check can discover the queue:

```bash
docker compose restart worker
```

The worker's SQS receive loop uses long polling with short local timeouts and
exponential backoff after polling errors. The fallback is selected at startup;
it is not an automatic live failover/reconnect loop after a successful SQS
connection is later lost. Message processing is currently a demonstrator
function, not business logic. Production use would require durable queue
provisioning, IAM credentials, retry/dead-letter policy, idempotent processing,
persistent monitoring, and secret management.

## Tests and lint

Run the API tests:

```bash
cd services/api
python -m pip install -r requirements.txt
python -m pytest -q
ruff check app tests
```

Run the worker tests (no AWS account or live LocalStack required):

```bash
cd services/worker
python -m pip install -r requirements.txt
python -m pytest -q
ruff check worker tests
```

The worker tests use only the in-memory queue and a local metrics HTTP server.
