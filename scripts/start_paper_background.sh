#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Missing ${PYTHON_BIN}" >&2
  exit 1
fi

OUTPUT_ROOT="${PAPER_OUTPUT_ROOT:-${ROOT_DIR}/runtime/paper_runs}"
DURATION_SECONDS="${PAPER_DURATION_SECONDS:-0}"
PRINT_EVERY_MS="${PAPER_PRINT_EVERY_MS:-30000}"
LOG_LEVEL="${PAPER_LOG_LEVEL:-INFO}"
MAKER_FEE_BPS="${PAPER_MAKER_FEE_BPS:-}"
TAKER_FEE_BPS="${PAPER_TAKER_FEE_BPS:-}"
HEALTH_EVERY_MS="${PAPER_HEALTH_EVERY_MS:-10000}"
TARGET_FILLS_PER_SYMBOL="${PAPER_TARGET_FILLS_PER_SYMBOL:-0}"
MAX_RECORD_ROOT_MB="${PAPER_MAX_RECORD_ROOT_MB:-0}"
STRATEGY_OVERRIDES_RAW="${PAPER_STRATEGY_OVERRIDES:-}"
PROFILE_OVERRIDES_RAW="${PAPER_PROFILE_OVERRIDES:-}"

if [[ $# -gt 0 ]]; then
  COINS=("$@")
else
  COINS=("BTC" "ETH" "xyz:CL" "xyz:BRENTOIL")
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
  "${PYTHON_BIN}" -m orderbook_trading.apps.hyperliquid_multi_paper
  --record-root "${RUN_DIR}"
  --duration "${DURATION_SECONDS}"
  --print-every-ms "${PRINT_EVERY_MS}"
  --health-every-ms "${HEALTH_EVERY_MS}"
  --target-fills-per-symbol "${TARGET_FILLS_PER_SYMBOL}"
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
  PID="$(pgrep -n -f "orderbook_trading.apps.hyperliquid_multi_paper .*${RUN_DIR}" || true)"
  if [[ -n "${PID}" ]]; then
    break
  fi
  sleep 0.2
done

if [[ -z "${PID}" ]]; then
  echo "Failed to determine Hyperliquid paper collector PID" >&2
  exit 1
fi

echo "${PID}" > "${PID_FILE}"

echo "Started Hyperliquid paper run"
echo "PID: ${PID}"
echo "Run dir: ${RUN_DIR}"
echo "Log file: ${LOG_FILE}"
echo "PID file: ${PID_FILE}"
echo "Coins: ${COINS[*]}"
echo
echo "Stop with:"
echo "  ${ROOT_DIR}/scripts/stop_paper_background.sh ${RUN_DIR}"
echo
echo "Check status with:"
echo "  ${ROOT_DIR}/scripts/status_paper_background.sh ${RUN_DIR}"
