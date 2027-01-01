# Kubernetes

Chart: `charts/terraguard` (api and worker Deployments, Services, ConfigMap, ServiceAccount,
API HPA, NetworkPolicies).

## Check before installing
The chart was written without the service source. Confirm in `values.yaml`:
- API listens on 8000 and serves `/health`
- the queue variable is `SQS_QUEUE_URL`
- both images run as UID 10001 with a read-only root filesystem (only `/tmp` is writable)
- `python` is on PATH in the worker image (used by its probes)

## Render
    helm lint charts/terraguard --strict
    helm template tg charts/terraguard -f charts/terraguard/values-dev.yaml

## Try on kind (not tested here)
    docker build -t terraguard-api:0.1.0 <api build context>
    docker build -t terraguard-worker:0.1.0 <worker build context>
    kind load docker-image terraguard-api:0.1.0 terraguard-worker:0.1.0
    helm install tg charts/terraguard -f charts/terraguard/values-dev.yaml \
      --set existingSecret=terraguard-aws

Create the `terraguard-aws` Secret yourself with dummy LocalStack credentials
(`AWS_ACCESS_KEY_ID=test`, `AWS_SECRET_ACCESS_KEY=test`). LocalStack is not part of the
chart: `localstack:4566` must resolve inside the cluster, or override `config`.

## Limits
- Worker probes only check that the process exists, not that it consumes messages.
- The HPA needs metrics-server.
- NetworkPolicy needs a CNI that enforces it. Egress ports are open to any destination.
- values-prod.yaml is illustrative. Images are not pushed anywhere.
