# Operator Runbook

This is the short daily-use runbook for `OrderBook_Trading`.

For full tool details, see [tools_manual.md](/root/OrderBook_Trading/docs/tools_manual.md).

## Before You Start

- Work from repo root: `/root/OrderBook_Trading`
- Make sure `.venv` exists
- Make sure the machine will not sleep
- Use small size first for any authenticated trading test

## Main Daily Tasks

### 1. Start Hyperliquid Shadow Run

Shortlist example:

```bash
SHADOW_TARGET_ENTRIES_PER_SYMBOL=100 \
SHADOW_MAX_RECORD_ROOT_MB=2048 \
./scripts/start_shadow_background.sh xyz:BRENTOIL xyz:CL
```

### 2. Start Binance Shadow Run

Shortlist example with current fee assumption:

```bash
BINANCE_SHADOW_MAKER_FEE_BPS=0.0 \
BINANCE_SHADOW_TAKER_FEE_BPS=4.0 \
BINANCE_SHADOW_TARGET_ENTRIES_PER_SYMBOL=100 \
BINANCE_SHADOW_MAX_RECORD_ROOT_MB=2048 \
./scripts/start_binance_shadow_background.sh ETHUSDC SOLUSDC
```

### 3. Check Run Status

Hyperliquid:

```bash
./scripts/status_shadow_background.sh latest
```

Binance:

```bash
./scripts/status_binance_shadow_background.sh latest
```

What to look for:
- `Status: running`
- `health.json` exists
- `entries` are increasing
- `gateway_errors` are not exploding
- `record_root_bytes` is within the limit you expect

### 4. Stop a Run

Hyperliquid:

```bash
./scripts/stop_shadow_background.sh latest
```

Binance:

```bash
./scripts/stop_binance_shadow_background.sh latest
```

### 5. Compare Finished Runs

Example:

```bash
.venv/bin/python -m orderbook_trading.apps.compare_shadow_runs \
  runtime/shadow_runs/20260420T121843Z \
  runtime/binance_shadow_runs/20260420T121843Z \
  --binance-maker-fee-bps 0 \
  --binance-taker-fee-bps 4 \
  --min-entries 5
```

Use this output to rank symbols by:
- `avg_expected_net_ticks`
- `entry_count`
- venue quality

If a symbol was auto-restarted into multiple run directories, use:

```bash
.venv/bin/python -m orderbook_trading.apps.aggregate_shadow_runs \
  runtime/shadow_runs/20260421T193202Z \
  runtime/shadow_runs/20260421T204803Z \
  runtime/binance_shadow_runs/20260421T002242Z \
  --binance-maker-fee-bps 0 \
  --binance-taker-fee-bps 4
```

## Binance Auth Checks

### Smoke Test

Use this before any Binance live trader run with orders enabled:

```bash
.venv/bin/python -m orderbook_trading.apps.binance_smoke_test \
  --testnet \
  --symbol ETHUSDC
```

Expected behavior:
- one post-only order is accepted
- the same order is canceled

### Binance Live Trader on Testnet

```bash
.venv/bin/python -m orderbook_trading.apps.binance_live_trader \
  --testnet \
  --enable-orders \
  --symbol ETHUSDC \
  --duration 60 \
  --size 0.009 \
  --max-position-qty 0.009 \
  --maker-fee-bps 0.0 \
  --taker-fee-bps 4.0
```

## Runtime Layout

Hyperliquid runs:
- `runtime/shadow_runs/<timestamp>/`

Binance runs:
- `runtime/binance_shadow_runs/<timestamp>/`

Important files:
- `manifest.json`
- `health.json`
- `shadow.log`
- `summary.json`
- per-symbol `market.ndjson`, `features.ndjson`, `decisions.ndjson`

## Quick Decisions

If a run has:
- very low `entries`
- many `STALE` or `ILLIQUID` decisions
- weak `avg_expected_net_ticks`

Then:
- stop it
- narrow the symbol list
- restart with better candidates

## Safety Rules

- Shadow runs do not place orders.
- `binance_live_trader.py` and Hyperliquid live trader paths can place real orders when `--enable-orders` is used.
- Use testnet first.
- Keep sizes minimal.
- Do not delete partial files inside a run directory. If you want cleanup, remove the whole run after analysis.

## Current Shortlist

Use these first:
- Binance: `ETHUSDC`, `SOLUSDC`
- Hyperliquid: `xyz:BRENTOIL`, `xyz:CL`
