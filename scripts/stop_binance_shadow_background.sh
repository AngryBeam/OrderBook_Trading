#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEFAULT_ROOT="${ROOT_DIR}/runtime/binance_shadow_runs"
TARGET="${1:-latest}"

resolve_run_dir() {
  local value="$1"
  if [[ "${value}" == "latest" ]]; then
    ls -1dt "${DEFAULT_ROOT}"/* 2>/dev/null | head -n 1
    return
  fi
  if [[ -d "${value}" ]]; then
    echo "${value}"
    return
  fi
  if [[ -f "${value}" ]]; then
    dirname "${value}"
    return
  fi
  if [[ -d "${DEFAULT_ROOT}/${value}" ]]; then
    echo "${DEFAULT_ROOT}/${value}"
    return
  fi
  return 1
}

RUN_DIR="$(resolve_run_dir "${TARGET}")" || {
  echo "Run directory not found for: ${TARGET}" >&2
  exit 1
}
PID_FILE="${RUN_DIR}/shadow.pid"

if [[ ! -f "${PID_FILE}" ]]; then
  echo "Missing PID file: ${PID_FILE}" >&2
  exit 1
fi

PID="$(cat "${PID_FILE}")"
if kill -0 "${PID}" 2>/dev/null; then
  kill "${PID}"
  echo "Sent SIGTERM to PID ${PID}"
else
  echo "PID ${PID} is not running"
fi

echo "Run dir: ${RUN_DIR}"
