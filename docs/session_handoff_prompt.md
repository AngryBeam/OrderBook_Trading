# OrderBook Trading Session Handoff Prompt

Use this document as the starting prompt/context for a new Codex session in
`/root/OrderBook_Trading`.

If the repo has just been pulled onto a new server, first follow
[new_server_setup.md](/root/OrderBook_Trading/docs/new_server_setup.md) to
install Python dependencies, create `.env` if needed, run tests, and start the
current paper campaign safely.

## Prompt To Paste Into A New Session

You are continuing work on the `OrderBook_Trading` project in
`/root/OrderBook_Trading`. Use the project skill if available:
`.agents/skills/orderbook-project/SKILL.md`.

The project is a short-horizon order-book/paper-trading research system. The
current stage is not live trading. The active work is paper validation on
Hyperliquid HIP-3 oil markets, especially `xyz:BRENTOIL`, to decide whether the
sticky passive-entry policy has real edge after accounting for fills, fees,
holding behavior, and tail losses.

Before changing anything, re-check runtime state because PIDs and run dirs can
become stale:

```bash
pgrep -af "orderbook_trading.apps.(hyperliquid_multi_paper|paper_run_watchdog)" || true
./scripts/status_paper_watchdog.sh /root/OrderBook_Trading/runtime/watchdog/paper/20260505T081409Z.pid
```

Then inspect the active paper runs:

```bash
for d in \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2/20260505T081349Z \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m/20260505T081356Z \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m/20260505T081402Z
do
  ./scripts/status_paper_background.sh "$d" | sed -n '1,100p'
done
```

Do not kill unrelated Python processes. If stopping active paper runs, stop the
paper watchdog first, otherwise it may restart the runs. Runtime files under
`runtime/` are local experiment data and must not be committed.

## Current Active Runs

As of 2026-05-05 16:28 Asia/Bangkok, these three runs were active and watched
by `runtime/watchdog/paper/20260505T081409Z.pid`:

| Variant | Run dir | PID at last check | Purpose |
| --- | --- | ---: | --- |
| `BRENTOIL sticky unlimited v2` | `runtime/paper_experiments/brentoil_sticky_unlimited_v2/20260505T081349Z` | `3524876` | Control: sticky passive entry without lifecycle exit guard. |
| `BRENTOIL sticky soft guard 15m` | `runtime/paper_experiments/brentoil_sticky_soft_guard_15m/20260505T081356Z` | `3524951` | Test whether a soft lifecycle guard cuts tail loss without killing hold edge. |
| `BRENTOIL sticky soft guard 30m` | `runtime/paper_experiments/brentoil_sticky_soft_guard_30m/20260505T081402Z` | `3525014` | Wider guard sensitivity test. |

The watchdog PID at last check was `3525095`:

```bash
./scripts/status_paper_watchdog.sh /root/OrderBook_Trading/runtime/watchdog/paper/20260505T081409Z.pid
```

All three runs use:

```text
symbol: xyz:BRENTOIL
maker_fee_bps: 0.29
taker_fee_bps: 0.86
profile override: hyperliquid_hip3_wide.setup_gate_mode=flow_book
allow_aggressive_entries=false
hold_passive_entries_until_toxic=true
max_order_age_ms=3000
target_fills_per_symbol=200
```

Variant-specific guard settings:

```text
unlimited:
  no position lifecycle guard

soft guard 15m:
  max_position_holding_ms=900000
  exit_adverse_ticks=100
  exit_on_toxic_regime=true

soft guard 30m:
  max_position_holding_ms=1800000
  exit_adverse_ticks=120
  exit_on_toxic_regime=true
```

Snapshot at 2026-05-05 16:28 Asia/Bangkok:

| Variant | Completed trades | Fills | Net PnL | Position | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| unlimited v2 | `71` | `142` | `+0.00239293264` | `0.0` | Best so far in current campaign. |
| soft guard 15m | `93` | `186` | `-0.00043234752` | `0.0` | More trades but fees/exit behavior made net negative. |
| soft guard 30m | `93` | `186` | `-0.00043234752` | `0.0` | Same result as 15m at this snapshot, likely same exit triggers so far. |

The runs are not finished until they hit target `200 fills` each or are stopped
manually. Re-check before drawing conclusions.

## What Was Implemented

The repo now has a working event-driven order-book/paper stack:

- Hyperliquid public market-data and paper runtime.
- Binance USD-M shadow/paper support.
- Recorder outputs under `runtime/`.
- Shadow analysis and replay analysis scripts.
- Paper order lifecycle recording and trade summaries.
- Paper fill markout analysis.
- Paper run report/funnel analysis.
- Paper watchdog with stale data detection and auto-restart.

Important files added or changed in this workstream:

```text
src/orderbook_trading/apps/paper_runtime.py
src/orderbook_trading/apps/paper_monitoring.py
src/orderbook_trading/apps/hyperliquid_multi_paper.py
src/orderbook_trading/apps/binance_multi_paper.py
src/orderbook_trading/apps/analyze_paper_runs.py
src/orderbook_trading/apps/paper_run_watchdog.py
src/orderbook_trading/analysis/paper_fill_markout.py
src/orderbook_trading/analysis/paper_run_report.py
src/orderbook_trading/replay/recorder.py
src/orderbook_trading/settings.py
scripts/start_paper_background.sh
scripts/status_paper_background.sh
scripts/stop_paper_background.sh
scripts/start_paper_watchdog.sh
scripts/status_paper_watchdog.sh
scripts/stop_paper_watchdog.sh
tests/test_paper_runtime.py
tests/test_paper_run_report.py
tests/test_paper_run_watchdog.py
tests/test_paper_fill_markout.py
```

Verification already run after the latest code changes:

```text
98 passed
```

Run again before committing or making further behavioral changes:

```bash
.venv/bin/python -m pytest
```

## Policy Changes And Rationale

### `cancel_reason`

`entry_canceled` order lifecycle events now include `cancel_reason`.

Why: previous experiments showed low fill rates, but the system only recorded
that entries were canceled, not why. After adding reasons, the main blocker for
passive fills was confirmed as `decision_no_trade` cancellation, not simply
short `max_order_age_ms`.

### `hold_passive_entries_until_toxic`

New `StrategyConfig` flag:

```text
hold_passive_entries_until_toxic: bool = False
```

When true, a passive entry is allowed to keep resting through transient
`NO_TRADE`, `ILLIQUID`, score, and ETA wobble. It still cancels on stale/toxic
regime or max order age.

Why: baseline passive orders were being canceled quickly when the signal flipped
back to `NO_TRADE`, causing very low fills. Sticky passive entry dramatically
improved fill rate.

### Lifecycle Exit Guards

New `StrategyConfig` fields:

```text
max_position_holding_ms: int = 0
exit_no_trade_after_ms: int = 0
exit_illiquid_after_ms: int = 0
exit_adverse_ticks: float = 0.0
exit_on_toxic_regime: bool = False
```

Why: sticky entries solved the fill problem but introduced position-hold risk.
The first guard experiment was too aggressive and lost money due to too many
forced/quick exits and fees. The current campaign is testing softer guards.

## Results So Far

### Key Historical Results

`BRENTOIL sticky unlimited` earlier campaign:

```text
completed_trades: 122
win_rate: 83.61%
gross_pnl: +0.0046200000
fees: 0.0015716082
net_pnl: +0.0030483918
position: flat
```

This was the strongest paper result so far.

`BRENTOIL sticky + guard 180s` earlier campaign:

```text
completed_trades: 50
win_rate: 0%
net_pnl: -0.00117684041
main exits: EXIT:no_trade_timeout, EXIT:regime_toxic
```

Conclusion: the 180s/no-trade/illiquid guard was too aggressive and killed the
hold edge.

`CL sticky + guard 180s` earlier campaign:

```text
completed_trades: 50
win_rate: 2%
net_pnl: -0.00052796066
```

Conclusion: do not prioritize `xyz:CL` until `BRENTOIL` lifecycle handling is
better understood.

Long passive runs stopped on 2026-05-05:

```text
xyz:CL long:
  final net: -0.00294943932
  forced_flatten: 1
  conclusion: weak, do not continue now

xyz:BRENTOIL long/passive:
  final net: +0.00015795190
  conclusion: positive but low-fill and weaker than sticky
```

## Why Current Campaign Exists

The user challenged an earlier over-simplified conclusion that "hold caused
losses" based on one open position. The correct research question is:

```text
Across a distribution of trades, does holding after sticky passive fills make
more than it loses, after fees and tail losses?
```

Therefore current campaign compares:

```text
1. sticky unlimited: measure raw hold edge
2. sticky soft guard 15m: reduce tail risk without exiting too early
3. sticky soft guard 30m: wider hold sensitivity
```

Do not conclude from a single open trade. Compare closed trades, health
mark-to-market, exit reason mix, holding time distribution, and post-fill
markouts.

## Recommended Next Actions

1. Monitor current runs until target `200 fills` each, or until a run stops.

2. If all runs finish, run paper reports:

```bash
.venv/bin/python -m orderbook_trading.apps.analyze_paper_runs \
  --markout-horizons 0.1,0.5,1,2,3,5,10,30,60,120,180,300 \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2/20260505T081349Z \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m/20260505T081356Z \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m/20260505T081402Z
```

3. Compare:

```text
completed_trades
entry fills / submitted entries
closed net PnL
health net PnL including unrealized
fees
win rate
avg net per trade
holding_ms distribution
exit_action counts
cancel_reason counts
post-fill markout by horizon
forced_flatten_fills
```

4. If soft guards still underperform unlimited, do not add more tight exits.
Consider a signal-aware exit instead:

```text
exit only when opposing continuation appears
exit only when adverse markout plus toxic regime aligns
exit on trend reversal rather than generic NO_TRADE/ILLIQUID timeout
```

5. If unlimited remains best but has dangerous open-position tail losses, design
a guard based on order-book reversal features rather than time alone.

## Useful Commands

Current active process check:

```bash
pgrep -af "orderbook_trading.apps.(hyperliquid_multi_paper|paper_run_watchdog)" || true
```

Stop current campaign safely:

```bash
./scripts/stop_paper_watchdog.sh /root/OrderBook_Trading/runtime/watchdog/paper/20260505T081409Z.pid
./scripts/stop_paper_background.sh /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2/20260505T081349Z
./scripts/stop_paper_background.sh /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m/20260505T081356Z
./scripts/stop_paper_background.sh /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m/20260505T081402Z
```

If a watchdog ignores SIGTERM and would restart stopped runs, kill only the
known project watchdog PID after confirming with `pgrep`:

```bash
kill -9 <paper_watchdog_pid>
```

Start commands for current campaign, if it needs to be recreated:

```bash
PAPER_OUTPUT_ROOT=/root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2 \
PAPER_MAKER_FEE_BPS=0.29 \
PAPER_TAKER_FEE_BPS=0.86 \
PAPER_TARGET_FILLS_PER_SYMBOL=200 \
PAPER_STRATEGY_OVERRIDES='allow_aggressive_entries=false;hold_passive_entries_until_toxic=true;max_order_age_ms=3000' \
PAPER_PROFILE_OVERRIDES='hyperliquid_hip3_wide.setup_gate_mode=flow_book' \
./scripts/start_paper_background.sh xyz:BRENTOIL

PAPER_OUTPUT_ROOT=/root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m \
PAPER_MAKER_FEE_BPS=0.29 \
PAPER_TAKER_FEE_BPS=0.86 \
PAPER_TARGET_FILLS_PER_SYMBOL=200 \
PAPER_STRATEGY_OVERRIDES='allow_aggressive_entries=false;hold_passive_entries_until_toxic=true;max_order_age_ms=3000;max_position_holding_ms=900000;exit_adverse_ticks=100;exit_on_toxic_regime=true' \
PAPER_PROFILE_OVERRIDES='hyperliquid_hip3_wide.setup_gate_mode=flow_book' \
./scripts/start_paper_background.sh xyz:BRENTOIL

PAPER_OUTPUT_ROOT=/root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m \
PAPER_MAKER_FEE_BPS=0.29 \
PAPER_TAKER_FEE_BPS=0.86 \
PAPER_TARGET_FILLS_PER_SYMBOL=200 \
PAPER_STRATEGY_OVERRIDES='allow_aggressive_entries=false;hold_passive_entries_until_toxic=true;max_order_age_ms=3000;max_position_holding_ms=1800000;exit_adverse_ticks=120;exit_on_toxic_regime=true' \
PAPER_PROFILE_OVERRIDES='hyperliquid_hip3_wide.setup_gate_mode=flow_book' \
./scripts/start_paper_background.sh xyz:BRENTOIL
```

## Safety And Git Notes

- Do not commit `.env`.
- Do not commit `runtime/`.
- Runtime data can be large. Keep it local.
- Do not kill unrelated Python processes.
- Do not use destructive git commands.
- Before committing code changes, rerun `.venv/bin/python -m pytest`.
