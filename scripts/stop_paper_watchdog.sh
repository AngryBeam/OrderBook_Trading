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

PID="$(cat "${PID_FILE}")"
if kill -0 "${PID}" 2>/dev/null; then
  kill "${PID}"
  echo "Sent SIGTERM to paper watchdog PID ${PID}"
else
  echo "Paper watchdog PID ${PID} is not running"
fi
