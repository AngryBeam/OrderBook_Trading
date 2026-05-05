# Developer Tools Guide

This document is for developers extending or maintaining the tool layer in `OrderBook_Trading`.

For operator-facing commands, see:
- [operator_runbook.md](/root/OrderBook_Trading/docs/operator_runbook.md)
- [tools_manual.md](/root/OrderBook_Trading/docs/tools_manual.md)

## Design Boundary

Keep these boundaries strict:

- adapters do transport, signing, auth, and venue normalization
- strategy code computes features and decisions only
- execution code owns order state and position accounting
- replay code re-simulates decisions and markouts
- analysis code ranks symbols and summarizes edge
- scripts only launch and manage runs

Do not push venue-specific behavior into:
- `strategy/`
- `features/`
- `risk/`

Put venue-specific behavior in:
- `src/orderbook_trading/adapters/<venue>/`
- venue-specific apps in `src/orderbook_trading/apps/`

## Current Tooling Map

### Analysis

- [entry_edge_analysis.py](/root/OrderBook_Trading/src/orderbook_trading/analysis/entry_edge_analysis.py)
  Fast analysis directly from `features.ndjson` and `decisions.ndjson`
- [shadow_analysis.py](/root/OrderBook_Trading/src/orderbook_trading/analysis/shadow_analysis.py)
  Replay-oriented summaries and threshold sweeps
- [compare_shadow_runs.py](/root/OrderBook_Trading/src/orderbook_trading/apps/compare_shadow_runs.py)
  Cross-run, cross-venue final comparison CLI
- [aggregate_shadow_runs.py](/root/OrderBook_Trading/src/orderbook_trading/apps/aggregate_shadow_runs.py)
  Aggregate restarted generations of the same symbol into one long-horizon view
- [analyze_multi_shadow_run.py](/root/OrderBook_Trading/src/orderbook_trading/apps/analyze_multi_shadow_run.py)
  Per-run replay analyzer

### Background Collection

- [hyperliquid_multi_shadow.py](/root/OrderBook_Trading/src/orderbook_trading/apps/hyperliquid_multi_shadow.py)
- [binance_multi_shadow.py](/root/OrderBook_Trading/src/orderbook_trading/apps/binance_multi_shadow.py)
- [shadow_monitoring.py](/root/OrderBook_Trading/src/orderbook_trading/apps/shadow_monitoring.py)

### Binance Auth and Execution

- [rest.py](/root/OrderBook_Trading/src/orderbook_trading/adapters/binance/rest.py)
- [execution.py](/root/OrderBook_Trading/src/orderbook_trading/adapters/binance/execution.py)
- [private_ws.py](/root/OrderBook_Trading/src/orderbook_trading/adapters/binance/private_ws.py)
- [binance_live_trader.py](/root/OrderBook_Trading/src/orderbook_trading/apps/binance_live_trader.py)
- [binance_smoke_test.py](/root/OrderBook_Trading/src/orderbook_trading/apps/binance_smoke_test.py)

### Shared Execution and Replay

- [execution_manager.py](/root/OrderBook_Trading/src/orderbook_trading/execution/execution_manager.py)
- [interfaces.py](/root/OrderBook_Trading/src/orderbook_trading/execution/interfaces.py)
- [replay_engine.py](/root/OrderBook_Trading/src/orderbook_trading/replay/replay_engine.py)

## How the Current Analysis Works

There are two analysis paths:

### Fast Path

`compare_shadow_runs.py` uses `entry_edge_analysis.py`.

`aggregate_shadow_runs.py` also uses `entry_edge_analysis.py`, but groups multiple run directories by `(venue, symbol)` so restarted generations can be analyzed as one combined sample.

It reads:
- `features.ndjson`
- `decisions.ndjson`

It does not rebuild the full market stream. It is intended for:
- fast ranking
- cross-venue comparison
- fee overrides
- shortlist selection

It models:
- maker/taker fees
- aggressive spread cost
- passive fill delay from `fill_eta_*`
- passive fill probability weighting from `fill_prob_*`

### Replay Path

`analyze_multi_shadow_run.py` and `shadow_analysis.py` use `ReplayEngine`.

It reads:
- `market.ndjson`

It recomputes:
- strategy traces
- entry markouts
- summary tables

Use replay when:
- you need deterministic recomputation
- you are tuning thresholds
- you want deeper inspection than ranking

## How Health and Stop Criteria Work

`shadow_monitoring.py` writes `health.json` while a run is live.

It tracks:
- book/trade event counts
- decision counts
- entry counts
- stale decisions
- gateway error counts
- last action and regime
- run directory size

Auto-stop triggers:
- `target_entries_per_symbol`
- `max_record_root_mb`

If you add a new collector, wire it through `ShadowRunMonitor` instead of inventing a second health system.

## Adding a New Venue

Minimum structure:

1. `adapters/<venue>/rest.py`
2. `adapters/<venue>/public_ws.py`
3. `adapters/<venue>/rules.py`
4. `adapters/<venue>/normalizer.py`
5. `adapters/<venue>/gateway.py`

If authenticated trading is needed:

6. `adapters/<venue>/execution.py`
7. `adapters/<venue>/private_ws.py`
8. app entrypoints in `apps/`

Requirements:
- keep output normalized to shared core types
- keep signed/auth logic inside adapter boundary
- make execution client satisfy `LimitOrderExecutionClient`
- update tests before relying on live credentials

## Adding a New Background Collector

Use the existing pattern:

1. load symbol metadata
2. write `manifest.json`
3. create one `Recorder` per symbol
4. create one `StrategyEngine` per symbol
5. feed public market data into the engine
6. log features and decisions
7. update `SymbolRuntimeStats`
8. run `ShadowRunMonitor`

Do not:
- mix symbols into one recorder directory
- skip `manifest.json`
- invent a new status file format

## Binance-Specific Notes

Current Binance execution path supports:
- signed REST order placement
- cancel
- open order sync
- position sync
- user data stream order/account updates
- testnet and mainnet credential loading

Important implementation details:
- post-only maps to Binance `GTX`
- order price and quantity are quantized from `exchangeInfo`
- account mode is detected from `positionSide/dual`
- in hedge mode the adapter sets `positionSide` automatically

When extending Binance support, verify against official docs before changing signed params or event assumptions.

## Testing

Primary local check:

```bash
.venv/bin/pytest -q
```

Current tooling tests cover:
- analysis helpers
- replay behavior
- monitoring
- Binance execution formatting and mode logic
- execution manager handling of venue event shapes

Use smoke tests for authenticated flows:

```bash
.venv/bin/python -m orderbook_trading.apps.binance_smoke_test --testnet --symbol ETHUSDC
```

Do not rely on unit tests alone for venue auth/order flows.

## Documentation Rules

When you add a new tool:

1. add or update tests
2. document the CLI in `docs/tools_manual.md`
3. if operator-facing, also update `docs/operator_runbook.md`
4. if it changes extension points or architecture, update this file

## Cleanup and Data Hygiene

Run data lives under `runtime/` and is gitignored.

Do not:
- force-add `runtime/`
- delete files inside an active run
- partially delete symbol files from a run and keep the manifest unchanged

If cleanup is needed:
- stop the run
- analyze it
- then remove the entire run directory

## Current Practical Workflow for Developers

1. run shadow campaigns on shortlist symbols
2. compare finished runs with `compare_shadow_runs.py`
3. validate execution path on testnet with smoke test
4. run live trader on testnet with small size
5. only then consider mainnet experiments
