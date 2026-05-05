#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WATCHDOG_ROOT="${ROOT_DIR}/runtime/watchdog/paper"
TARGET="${1:-latest}"

resolve_pid_file() {
  local value="$1"
  if [[ "${value}" == "latest" ]]; then
    ls -1t "${WATCHDOG_ROOT}"/*.pid 2>/dev/null | head -n 1
    return
  fi
  if [[ -f "${value}" ]]; then
    echo "${value}"
    return
  fi
  if [[ -f "${WATCHDOG_ROOT}/${value}" ]]; then
    echo "${WATCHDOG_ROOT}/${value}"
    return
  fi
  if [[ -f "${WATCHDOG_ROOT}/${value}.pid" ]]; then
    echo "${WATCHDOG_ROOT}/${value}.pid"
    return
  fi
  return 1
}

PID_FILE="$(resolve_pid_file "${TARGET}")" || {
  echo "Paper watchdog PID file not found for: ${TARGET}" >&2
  exit 1
}
LOG_FILE="${PID_FILE%.pid}.log"

echo "PID file: ${PID_FILE}"
if [[ -f "${PID_FILE}" ]]; then
  PID="$(cat "${PID_FILE}")"
  echo "PID: ${PID}"
  if kill -0 "${PID}" 2>/dev/null; then
    echo "Status: running"
  else
    echo "Status: stopped"
  fi
fi
if [[ -f "${LOG_FILE}" ]]; then
  echo "Log file: ${LOG_FILE}"
  echo
  tail -n 40 "${LOG_FILE}"
fi
