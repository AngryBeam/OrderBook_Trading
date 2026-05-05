#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Missing ${PYTHON_BIN}" >&2
  exit 1
fi

OUTPUT_ROOT="${BINANCE_SHADOW_OUTPUT_ROOT:-${ROOT_DIR}/runtime/binance_shadow_runs}"
DURATION_SECONDS="${BINANCE_SHADOW_DURATION_SECONDS:-0}"
PRINT_EVERY_MS="${BINANCE_SHADOW_PRINT_EVERY_MS:-30000}"
LOG_LEVEL="${BINANCE_SHADOW_LOG_LEVEL:-INFO}"
DEPTH_SPEED="${BINANCE_SHADOW_DEPTH_SPEED:-100ms}"
MAKER_FEE_BPS="${BINANCE_SHADOW_MAKER_FEE_BPS:-0.0}"
TAKER_FEE_BPS="${BINANCE_SHADOW_TAKER_FEE_BPS:-0.0}"
HEALTH_EVERY_MS="${BINANCE_SHADOW_HEALTH_EVERY_MS:-10000}"
TARGET_ENTRIES_PER_SYMBOL="${BINANCE_SHADOW_TARGET_ENTRIES_PER_SYMBOL:-0}"
MAX_RECORD_ROOT_MB="${BINANCE_SHADOW_MAX_RECORD_ROOT_MB:-0}"
STRATEGY_OVERRIDES_RAW="${BINANCE_SHADOW_STRATEGY_OVERRIDES:-}"
PROFILE_OVERRIDES_RAW="${BINANCE_SHADOW_PROFILE_OVERRIDES:-}"

if [[ $# -gt 0 ]]; then
  SYMBOLS=("$@")
else
  SYMBOLS=("BTCUSDC" "ETHUSDC" "SOLUSDC" "BNBUSDC" "XRPUSDC" "LINKUSDC")
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="${OUTPUT_ROOT}/${TIMESTAMP}"
LOG_FILE="${RUN_DIR}/shadow.log"
PID_FILE="${RUN_DIR}/shadow.pid"

mkdir -p "${RUN_DIR}"

CMD=(
  "${PYTHON_BIN}" -m orderbook_trading.apps.binance_multi_shadow
  --record-root "${RUN_DIR}"
  --duration "${DURATION_SECONDS}"
  --depth-speed "${DEPTH_SPEED}"
  --maker-fee-bps "${MAKER_FEE_BPS}"
  --taker-fee-bps "${TAKER_FEE_BPS}"
  --print-every-ms "${PRINT_EVERY_MS}"
  --health-every-ms "${HEALTH_EVERY_MS}"
  --target-entries-per-symbol "${TARGET_ENTRIES_PER_SYMBOL}"
  --max-record-root-mb "${MAX_RECORD_ROOT_MB}"
  --log-level "${LOG_LEVEL}"
  --symbols "${SYMBOLS[@]}"
)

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
  PID="$(pgrep -n -f "orderbook_trading.apps.binance_multi_shadow .*${RUN_DIR}" || true)"
  if [[ -n "${PID}" ]]; then
    break
  fi
  sleep 0.2
done

if [[ -z "${PID}" ]]; then
  echo "Failed to determine Binance shadow collector PID" >&2
  exit 1
fi

echo "${PID}" > "${PID_FILE}"

echo "Started Binance shadow run"
echo "PID: ${PID}"
echo "Run dir: ${RUN_DIR}"
echo "Log file: ${LOG_FILE}"
echo "PID file: ${PID_FILE}"
echo "Symbols: ${SYMBOLS[*]}"
echo "Depth speed: ${DEPTH_SPEED}"
echo "Maker fee bps: ${MAKER_FEE_BPS}"
echo "Taker fee bps: ${TAKER_FEE_BPS}"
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
echo "  ${ROOT_DIR}/scripts/stop_binance_shadow_background.sh ${RUN_DIR}"
echo
echo "Check status with:"
echo "  ${ROOT_DIR}/scripts/status_binance_shadow_background.sh ${RUN_DIR}"
