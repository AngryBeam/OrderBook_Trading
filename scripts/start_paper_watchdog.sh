#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Missing ${PYTHON_BIN}" >&2
  exit 1
fi

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <run-dir> [<run-dir> ...]" >&2
  exit 1
fi

WATCHDOG_ROOT="${PAPER_WATCHDOG_ROOT:-${ROOT_DIR}/runtime/watchdog/paper}"
POLL_SECONDS="${PAPER_WATCHDOG_POLL_SECONDS:-60}"
HEALTH_STALE_SECONDS="${PAPER_WATCHDOG_HEALTH_STALE_SECONDS:-180}"
DATA_STALE_SECONDS="${PAPER_WATCHDOG_DATA_STALE_SECONDS:-300}"
AUTO_RESTART="${PAPER_WATCHDOG_AUTO_RESTART:-1}"
RESTART_COOLDOWN_SECONDS="${PAPER_WATCHDOG_RESTART_COOLDOWN_SECONDS:-120}"
LOG_LEVEL="${PAPER_WATCHDOG_LOG_LEVEL:-INFO}"

mkdir -p "${WATCHDOG_ROOT}"

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG_FILE="${WATCHDOG_ROOT}/${TIMESTAMP}.log"
PID_FILE="${WATCHDOG_ROOT}/${TIMESTAMP}.pid"

CMD=(
  "${PYTHON_BIN}" -m orderbook_trading.apps.paper_run_watchdog
  --poll-seconds "${POLL_SECONDS}"
  --health-stale-seconds "${HEALTH_STALE_SECONDS}"
  --data-stale-seconds "${DATA_STALE_SECONDS}"
  --restart-cooldown-seconds "${RESTART_COOLDOWN_SECONDS}"
  --log-level "${LOG_LEVEL}"
)

if [[ "${AUTO_RESTART}" == "1" ]]; then
  CMD+=(--auto-restart)
fi

CMD+=("$@")

setsid -f "${CMD[@]}" >"${LOG_FILE}" 2>&1 < /dev/null

FIRST_RUN_DIR="$1"
PID=""
for _ in {1..20}; do
  PID="$(pgrep -n -f "orderbook_trading.apps.paper_run_watchdog .*${FIRST_RUN_DIR}" || true)"
  if [[ -n "${PID}" ]]; then
    break
  fi
  sleep 0.2
done

if [[ -z "${PID}" ]]; then
  echo "Failed to determine paper watchdog PID" >&2
  exit 1
fi

echo "${PID}" > "${PID_FILE}"

echo "Started paper watchdog"
echo "PID: ${PID}"
echo "Log file: ${LOG_FILE}"
echo "PID file: ${PID_FILE}"
echo "Auto restart: ${AUTO_RESTART}"
echo "Restart cooldown seconds: ${RESTART_COOLDOWN_SECONDS}"
echo "Watching:"
printf '  %s\n' "$@"
