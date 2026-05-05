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
  if [[ -d "${DEFAULT_ROOT}/${value}" ]]; then
    echo "${DEFAULT_ROOT}/${value}"
    return
  fi
  if [[ -f "${value}" ]]; then
    dirname "${value}"
    return
  fi
  return 1
}

RUN_DIR="$(resolve_run_dir "${TARGET}")" || {
  echo "Run directory not found for: ${TARGET}" >&2
  exit 1
}
PID_FILE="${RUN_DIR}/shadow.pid"
LOG_FILE="${RUN_DIR}/shadow.log"
MANIFEST_FILE="${RUN_DIR}/manifest.json"
SUMMARY_FILE="${RUN_DIR}/summary.json"
HEALTH_FILE="${RUN_DIR}/health.json"

echo "Run dir: ${RUN_DIR}"
if [[ -f "${PID_FILE}" ]]; then
  PID="$(cat "${PID_FILE}")"
  echo "PID: ${PID}"
  if kill -0 "${PID}" 2>/dev/null; then
    echo "Status: running"
  else
    echo "Status: stopped"
  fi
else
  echo "PID: missing"
fi

if [[ -f "${MANIFEST_FILE}" ]]; then
  echo "Manifest: ${MANIFEST_FILE}"
fi
if [[ -f "${SUMMARY_FILE}" ]]; then
  echo "Summary: ${SUMMARY_FILE}"
fi
if [[ -f "${HEALTH_FILE}" ]]; then
  echo "Health: ${HEALTH_FILE}"
fi
if [[ -f "${LOG_FILE}" ]]; then
  echo "Log file: ${LOG_FILE}"
  echo
  if [[ -f "${HEALTH_FILE}" ]]; then
    sed -n '1,80p' "${HEALTH_FILE}"
    echo
  fi
  tail -n 20 "${LOG_FILE}"
fi
