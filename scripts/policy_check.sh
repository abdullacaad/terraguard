#!/usr/bin/env bash
set -euo pipefail

PLAN_JSON="${1:-}"
POLICY_DIR="${POLICY_DIR:-policy}"
TF_DIR="${TF_DIR:-.}"

if [[ -z "${PLAN_JSON}" || ! -f "${PLAN_JSON}" ]]; then
  echo "Usage: $0 <path-to-terraform-plan.json>" >&2
  exit 1
fi

STATUS=0

# 1. Conftest (OPA Rego policies)
if command -v conftest >/dev/null 2>&1; then
  echo "==> Running conftest against ${PLAN_JSON} using ${POLICY_DIR}"
  if ! conftest test "${PLAN_JSON}" -p "${POLICY_DIR}"; then
    STATUS=1
  fi
else
  echo "==> SKIP conftest: binary not found on PATH"
fi

# 2. Checkov (optional static analysis)
if command -v checkov >/dev/null 2>&1; then
  echo "==> Running checkov against ${TF_DIR}"
  if ! checkov -d "${TF_DIR}" --quiet; then
    STATUS=1
  fi
else
  echo "==> SKIP checkov: binary not found on PATH"
fi

# 3. TFLint (optional linter)
if command -v tflint >/dev/null 2>&1; then
  echo "==> Running tflint in ${TF_DIR}"
  if ! tflint --chdir="${TF_DIR}" --recursive; then
    STATUS=1
  fi
else
  echo "==> SKIP tflint: binary not found on PATH"
fi

exit "${STATUS}"
