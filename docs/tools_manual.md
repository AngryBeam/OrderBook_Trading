# Tools Manual

This document describes the operator-facing tools in `OrderBook_Trading`.

It focuses on:
- shadow data collection
- background run management
- replay and cross-venue analysis
- Binance testnet/live execution tools
- runtime output files

It does not repeat the strategy design from `docs/starter/blueprint.md`.

## Prerequisites

- Python virtualenv at `.venv`
- project installed in editable mode or runnable from repo root
- `.env` populated when using authenticated tools

Relevant env vars:

Hyperliquid
- `HYPERLIQUID_PRIVATE_KEY`
- `HYPERLIQUID_ACCOUNT_ADDRESS`
- `HYPERLIQUID_TESTNET_PRIVATE_KEY`
- `HYPERLIQUID_TESTNET_ACCOUNT_ADDRESS`

Binance
- `BINANCE_API_KEY`
- `BINANCE_API_SECRET`
- `BINANCE_TESTNET_API_KEY`
- `BINANCE_TESTNET_API_SECRET`

## Runtime Output

Shadow runs write replay-ready files under `runtime/`.

Hyperliquid
- `runtime/shadow_runs/<timestamp>/`

Binance
- `runtime/binance_shadow_runs/<timestamp>/`

Each run directory contains:
- `manifest.json`: run metadata and symbol list
- `health.json`: live status, entry counts, disk usage, gateway errors
- `shadow.log`: process log
- `shadow.pid`: background PID
- `summary.json`: final summary when the run exits cleanly

Each symbol subdirectory contains:
- `market.ndjson`: book and trade events
- `features.ndjson`: computed feature snapshots
- `decisions.ndjson`: strategy decisions
- `orders.ndjson`: order lifecycle logs
- `fills.ndjson`: fill logs

`runtime/` is already ignored by git.

## Tool Catalog

### 1. Hyperliquid Background Shadow Run

Launcher:
- [start_shadow_background.sh](/root/OrderBook_Trading/scripts/start_shadow_background.sh)

Status:
- [status_shadow_background.sh](/root/OrderBook_Trading/scripts/status_shadow_background.sh)

Stop:
- [stop_shadow_background.sh](/root/OrderBook_Trading/scripts/stop_shadow_background.sh)

Default watchlist:
- `xyz:CL`
- `HYPE`
- `ETH`
- `xyz:BRENTOIL`
- `SOL`
- `xyz:SP500`

Start with defaults:

```bash
./scripts/start_shadow_background.sh
```

Start specific symbols:

```bash
./scripts/start_shadow_background.sh xyz:BRENTOIL xyz:CL
```

Start with stop criteria:

```bash
SHADOW_TARGET_ENTRIES_PER_SYMBOL=100 \
SHADOW_MAX_RECORD_ROOT_MB=2048 \
./scripts/start_shadow_background.sh xyz:BRENTOIL xyz:CL
```

Useful env knobs:
- `SHADOW_DURATION_SECONDS`
- `SHADOW_PRINT_EVERY_MS`
- `SHADOW_LOG_LEVEL`
- `SHADOW_HEALTH_EVERY_MS`
- `SHADOW_TARGET_ENTRIES_PER_SYMBOL`
- `SHADOW_MAX_RECORD_ROOT_MB`

Behavior:
- uses public Hyperliquid data only
- writes `health.json` during the run
- can auto-stop when every symbol reaches the target entry count
- can auto-stop when the run directory exceeds the configured size limit

### 2. Binance Background Shadow Run

Launcher:
- [start_binance_shadow_background.sh](/root/OrderBook_Trading/scripts/start_binance_shadow_background.sh)

Status:
- [status_binance_shadow_background.sh](/root/OrderBook_Trading/scripts/status_binance_shadow_background.sh)

Stop:
- [stop_binance_shadow_background.sh](/root/OrderBook_Trading/scripts/stop_binance_shadow_background.sh)

Default watchlist:
- `BTCUSDC`
- `ETHUSDC`
- `SOLUSDC`
- `BNBUSDC`
- `XRPUSDC`
- `LINKUSDC`

Start with defaults:

```bash
./scripts/start_binance_shadow_background.sh
```

Start shortlist with current fee assumption:

```bash
BINANCE_SHADOW_MAKER_FEE_BPS=0.0 \
BINANCE_SHADOW_TAKER_FEE_BPS=4.0 \
BINANCE_SHADOW_TARGET_ENTRIES_PER_SYMBOL=100 \
BINANCE_SHADOW_MAX_RECORD_ROOT_MB=2048 \
./scripts/start_binance_shadow_background.sh ETHUSDC SOLUSDC
```

Useful env knobs:
- `BINANCE_SHADOW_DURATION_SECONDS`
- `BINANCE_SHADOW_PRINT_EVERY_MS`
- `BINANCE_SHADOW_LOG_LEVEL`
- `BINANCE_SHADOW_DEPTH_SPEED`
- `BINANCE_SHADOW_MAKER_FEE_BPS`
- `BINANCE_SHADOW_TAKER_FEE_BPS`
- `BINANCE_SHADOW_HEALTH_EVERY_MS`
- `BINANCE_SHADOW_TARGET_ENTRIES_PER_SYMBOL`
- `BINANCE_SHADOW_MAX_RECORD_ROOT_MB`

Behavior:
- uses public Binance USD-M data only
- no API key required for shadow recording
- fee values only affect live shadow decisions recorded during the run
- final analysis can still override fees later

### 3. Cross-Run Final Comparison

Tool:
- [compare_shadow_runs.py](/root/OrderBook_Trading/src/orderbook_trading/apps/compare_shadow_runs.py)
- [aggregate_shadow_runs.py](/root/OrderBook_Trading/src/orderbook_trading/apps/aggregate_shadow_runs.py)

Purpose:
- compare one or more stopped run directories
- rank symbols by executable edge
- override fees by venue
- include passive fill delay and fill-probability weighting

Example:

```bash
.venv/bin/python -m orderbook_trading.apps.compare_shadow_runs \
  runtime/shadow_runs/20260420T004357Z \
  runtime/binance_shadow_runs/20260420T010850Z \
  --binance-maker-fee-bps 0 \
  --binance-taker-fee-bps 4 \
  --min-entries 5
```

Important options:
- `--binance-maker-fee-bps`
- `--binance-taker-fee-bps`
- `--hyperliquid-maker-fee-bps`
- `--hyperliquid-taker-fee-bps`
- `--aggressive-slippage-ticks`
- `--passive-fill-horizon-ms`
- `--no-passive-fill-probability-weight`
- `--min-entries`

Output:
- JSON report to stdout
- per-run ranking
- combined ranking across venues
- short ranking filtered by minimum entries

Interpretation:
- `avg_raw_ticks`: raw directional markout
- `avg_net_ticks`: raw minus modeled cost
- `avg_expected_net_ticks`: net markout weighted by passive fill probability
- `entry_count`: only real entry decisions from the recording

Recommended usage:
- use this as the main final ranking tool
- prefer `avg_expected_net_ticks[1000]` and `[2000]` over raw edge alone
- use `aggregate_shadow_runs.py` when a symbol has been auto-restarted across multiple run directories and you want one combined long-horizon view

### 4. Binance Live Trader

Tool:
- [binance_live_trader.py](/root/OrderBook_Trading/src/orderbook_trading/apps/binance_live_trader.py)

Purpose:
- run the full strategy loop on Binance USD-M
- supports shadow mode and authenticated order mode
- supports Binance testnet

Shadow-only example:

```bash
.venv/bin/python -m orderbook_trading.apps.binance_live_trader \
  --symbol ETHUSDC \
  --duration 60 \
  --maker-fee-bps 0.0 \
  --taker-fee-bps 4.0
```

Testnet orders example:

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

Mainnet safety:
- `--enable-orders` without `--testnet` also requires `--confirm-mainnet`

Behavior:
- public data path from Binance USD-M market streams
- private path from signed REST plus user data stream
- syncs open orders and position state into the local OMS
- uses the same strategy/risk/execution stack as Hyperliquid

Notes:
- Binance account mode can be one-way or hedge mode
- the adapter detects current position mode and sends `positionSide` when needed
- post-only orders use Binance `GTX`

### 5. Binance Auth Smoke Test

Tool:
- [binance_smoke_test.py](/root/OrderBook_Trading/src/orderbook_trading/apps/binance_smoke_test.py)

Purpose:
- verify Binance credentials
- verify signed order placement
- verify cancel path

Example:

```bash
.venv/bin/python -m orderbook_trading.apps.binance_smoke_test \
  --testnet \
  --symbol ETHUSDC
```

Behavior:
- loads symbol metadata
- chooses a minimum valid quantity if `--qty` is omitted
- places one post-only order
- cancels the order immediately

Use this before enabling `binance_live_trader --enable-orders`.

### 6. Existing Replay-Based Analyzer

Tool:
- [analyze_multi_shadow_run.py](/root/OrderBook_Trading/src/orderbook_trading/apps/analyze_multi_shadow_run.py)

Purpose:
- deeper replay-oriented analysis over one multi-symbol run
- scenario-based fee comparison

Example:

```bash
.venv/bin/python -m orderbook_trading.apps.analyze_multi_shadow_run \
  runtime/binance_shadow_runs/20260420T010850Z \
  --scenarios actual maker_zero all_zero
```

Use this when you want deeper replay summaries inside one venue.
Use `compare_shadow_runs.py` when you want fast cross-venue ranking.

## Recommended Workflows

### Workflow A: Long Shadow Campaign

1. Start shortlist runs in background.
2. Use `status_*` to inspect `health.json`.
3. Let the run stop on target entries or disk limit, or stop it manually.
4. Run `compare_shadow_runs.py` on the finished runs.

### Workflow B: Binance Execution Validation

1. Run `binance_smoke_test.py --testnet`.
2. If smoke test passes, run `binance_live_trader.py --testnet --enable-orders`.
3. Keep size small until strategy edge is validated by shadow data.

### Workflow C: Final Symbol Ranking

1. Freeze stopped run directories.
2. Run `compare_shadow_runs.py` with the fee scenario you care about.
3. Keep only symbols with both:
- enough entries
- positive `avg_expected_net_ticks`

## Health File Guide

`health.json` is the live progress file for background collectors.

Top-level fields:
- `status`
- `uptime_seconds`
- `record_root_bytes`
- `target_entries_per_symbol`
- `max_record_root_mb`
- `symbols`

Per-symbol fields:
- `book_events`
- `trade_events`
- `decisions`
- `entries`
- `stale_decisions`
- `gateway_errors`
- `last_decision_ts`
- `last_action`
- `last_regime`
- `action_counts`
- `regime_counts`

Use it to answer:
- Is the run healthy?
- Are entries happening?
- Is one symbol mostly `STALE` or `ILLIQUID`?
- Is the run large enough to stop?

## Safety Notes

- Shadow collectors do not place orders.
- `runtime/` is ignored by git, but do not force-add it.
- `binance_live_trader.py` and Hyperliquid live trader tools can place real orders when `--enable-orders` is used.
- Prefer testnet first.
- Keep size minimal until the symbol remains positive across repeated shadow campaigns.

## Current Recommendation

For the current shortlist, use:
- Binance: `ETHUSDC`, `SOLUSDC`
- Hyperliquid: `xyz:BRENTOIL`, `xyz:CL`

Start with shadow collection.
Only move to authenticated trading tests after shadow data still shows repeatable edge.
