#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Missing ${PYTHON_BIN}" >&2
  exit 1
fi

OUTPUT_ROOT="${BINANCE_PAPER_OUTPUT_ROOT:-${ROOT_DIR}/runtime/binance_paper_runs}"
DURATION_SECONDS="${BINANCE_PAPER_DURATION_SECONDS:-0}"
PRINT_EVERY_MS="${BINANCE_PAPER_PRINT_EVERY_MS:-30000}"
LOG_LEVEL="${BINANCE_PAPER_LOG_LEVEL:-INFO}"
DEPTH_SPEED="${BINANCE_PAPER_DEPTH_SPEED:-100ms}"
MAKER_FEE_BPS="${BINANCE_PAPER_MAKER_FEE_BPS:-0.0}"
TAKER_FEE_BPS="${BINANCE_PAPER_TAKER_FEE_BPS:-4.0}"
HEALTH_EVERY_MS="${BINANCE_PAPER_HEALTH_EVERY_MS:-10000}"
TARGET_FILLS_PER_SYMBOL="${BINANCE_PAPER_TARGET_FILLS_PER_SYMBOL:-0}"
MAX_RECORD_ROOT_MB="${BINANCE_PAPER_MAX_RECORD_ROOT_MB:-0}"
STRATEGY_OVERRIDES_RAW="${BINANCE_PAPER_STRATEGY_OVERRIDES:-}"
PROFILE_OVERRIDES_RAW="${BINANCE_PAPER_PROFILE_OVERRIDES:-}"

if [[ $# -gt 0 ]]; then
  SYMBOLS=("$@")
else
  SYMBOLS=("BTCUSDC" "ETHUSDC" "BNBUSDC")
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="${OUTPUT_ROOT}/${TIMESTAMP}"
if [[ -e "${RUN_DIR}" ]]; then
  SUFFIX=1
  while [[ -e "${RUN_DIR}_$(printf '%02d' "${SUFFIX}")" ]]; do
    SUFFIX=$((SUFFIX + 1))
  done
  RUN_DIR="${RUN_DIR}_$(printf '%02d' "${SUFFIX}")"
fi
LOG_FILE="${RUN_DIR}/paper.log"
PID_FILE="${RUN_DIR}/paper.pid"

mkdir -p "${RUN_DIR}"

CMD=(
  "${PYTHON_BIN}" -m orderbook_trading.apps.binance_multi_paper
  --record-root "${RUN_DIR}"
  --duration "${DURATION_SECONDS}"
  --depth-speed "${DEPTH_SPEED}"
  --maker-fee-bps "${MAKER_FEE_BPS}"
  --taker-fee-bps "${TAKER_FEE_BPS}"
  --print-every-ms "${PRINT_EVERY_MS}"
  --health-every-ms "${HEALTH_EVERY_MS}"
  --target-fills-per-symbol "${TARGET_FILLS_PER_SYMBOL}"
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
  PID="$(pgrep -n -f "orderbook_trading.apps.binance_multi_paper .*${RUN_DIR}" || true)"
  if [[ -n "${PID}" ]]; then
    break
  fi
  sleep 0.2
done

if [[ -z "${PID}" ]]; then
  echo "Failed to determine Binance paper collector PID" >&2
  exit 1
fi

echo "${PID}" > "${PID_FILE}"

echo "Started Binance paper run"
echo "PID: ${PID}"
echo "Run dir: ${RUN_DIR}"
echo "Log file: ${LOG_FILE}"
echo "PID file: ${PID_FILE}"
echo "Symbols: ${SYMBOLS[*]}"
echo
echo "Stop with:"
echo "  ${ROOT_DIR}/scripts/stop_binance_paper_background.sh ${RUN_DIR}"
echo
echo "Check status with:"
echo "  ${ROOT_DIR}/scripts/status_binance_paper_background.sh ${RUN_DIR}"
