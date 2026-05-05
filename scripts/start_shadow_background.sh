#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Missing ${PYTHON_BIN}" >&2
  exit 1
fi

OUTPUT_ROOT="${SHADOW_OUTPUT_ROOT:-${ROOT_DIR}/runtime/shadow_runs}"
DURATION_SECONDS="${SHADOW_DURATION_SECONDS:-0}"
PRINT_EVERY_MS="${SHADOW_PRINT_EVERY_MS:-30000}"
LOG_LEVEL="${SHADOW_LOG_LEVEL:-INFO}"
MAKER_FEE_BPS="${SHADOW_MAKER_FEE_BPS:-}"
TAKER_FEE_BPS="${SHADOW_TAKER_FEE_BPS:-}"
HEALTH_EVERY_MS="${SHADOW_HEALTH_EVERY_MS:-10000}"
TARGET_ENTRIES_PER_SYMBOL="${SHADOW_TARGET_ENTRIES_PER_SYMBOL:-0}"
MAX_RECORD_ROOT_MB="${SHADOW_MAX_RECORD_ROOT_MB:-0}"
STRATEGY_OVERRIDES_RAW="${SHADOW_STRATEGY_OVERRIDES:-}"
PROFILE_OVERRIDES_RAW="${SHADOW_PROFILE_OVERRIDES:-}"

if [[ $# -gt 0 ]]; then
  COINS=("$@")
else
  COINS=("xyz:CL" "HYPE" "ETH" "xyz:BRENTOIL" "SOL" "xyz:SP500")
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="${OUTPUT_ROOT}/${TIMESTAMP}"
LOG_FILE="${RUN_DIR}/shadow.log"
PID_FILE="${RUN_DIR}/shadow.pid"

mkdir -p "${RUN_DIR}"

CMD=(
  "${PYTHON_BIN}" -m orderbook_trading.apps.hyperliquid_multi_shadow
  --record-root "${RUN_DIR}"
  --duration "${DURATION_SECONDS}"
  --print-every-ms "${PRINT_EVERY_MS}"
  --health-every-ms "${HEALTH_EVERY_MS}"
  --target-entries-per-symbol "${TARGET_ENTRIES_PER_SYMBOL}"
  --max-record-root-mb "${MAX_RECORD_ROOT_MB}"
  --log-level "${LOG_LEVEL}"
  --coins "${COINS[@]}"
)

if [[ -n "${MAKER_FEE_BPS}" ]]; then
  CMD+=(--maker-fee-bps "${MAKER_FEE_BPS}")
fi

if [[ -n "${TAKER_FEE_BPS}" ]]; then
  CMD+=(--taker-fee-bps "${TAKER_FEE_BPS}")
fi

if [[ -n "${STRATEGY_OVERRIDES_RAW}" ]]; then
  IFS=';' read -r -a STRATEGY_OVERRIDES <<< "${STRATEGY_OVERRIDES_RAW}"
  for override in "${STRATEGY_OVERRIDES[@]}"; do
    [[ -n "${override}" ]] || continue
    CMD+=(--override "${override}")
  done
fi

if [[ -n "${PROFILE_OVERRIDES_RAW}" ]]; then
  IFS=';' read -r -a PROFILE_OVERRIDES <<< "${PROFILE_OVERRIDES_RAW}"
  for override in "${PROFILE_OVERRIDES[@]}"; do
    [[ -n "${override}" ]] || continue
    CMD+=(--profile-override "${override}")
  done
fi

setsid -f "${CMD[@]}" >"${LOG_FILE}" 2>&1 < /dev/null

PID=""
for _ in {1..20}; do
  PID="$(pgrep -n -f "orderbook_trading.apps.hyperliquid_multi_shadow .*${RUN_DIR}" || true)"
  if [[ -n "${PID}" ]]; then
    break
  fi
  sleep 0.2
done

if [[ -z "${PID}" ]]; then
  echo "Failed to determine shadow collector PID" >&2
  exit 1
fi

echo "${PID}" > "${PID_FILE}"

echo "Started shadow run"
echo "PID: ${PID}"
echo "Run dir: ${RUN_DIR}"
echo "Log file: ${LOG_FILE}"
echo "PID file: ${PID_FILE}"
echo "Coins: ${COINS[*]}"
if [[ -n "${MAKER_FEE_BPS}" ]]; then
  echo "Maker fee bps override: ${MAKER_FEE_BPS}"
fi
if [[ -n "${TAKER_FEE_BPS}" ]]; then
  echo "Taker fee bps override: ${TAKER_FEE_BPS}"
fi
if [[ -n "${STRATEGY_OVERRIDES_RAW}" ]]; then
  echo "Strategy overrides: ${STRATEGY_OVERRIDES_RAW}"
fi
if [[ -n "${PROFILE_OVERRIDES_RAW}" ]]; then
  echo "Profile overrides: ${PROFILE_OVERRIDES_RAW}"
fi
echo "Health every ms: ${HEALTH_EVERY_MS}"
echo "Target entries per symbol: ${TARGET_ENTRIES_PER_SYMBOL}"
echo "Max record root MB: ${MAX_RECORD_ROOT_MB}"
echo
echo "Stop with:"
echo "  ${ROOT_DIR}/scripts/stop_shadow_background.sh ${RUN_DIR}"
echo
echo "Check status with:"
echo "  ${ROOT_DIR}/scripts/status_shadow_background.sh ${RUN_DIR}"
