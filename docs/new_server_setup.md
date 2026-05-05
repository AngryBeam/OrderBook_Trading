# New Server Setup And Run Instructions

Use this when a new server pulls `OrderBook_Trading` and needs to run the
current paper/shadow tooling from a clean machine.

## Scope

This repo is currently a research and paper-validation system, not a production
live-trading deployment. Default to paper/shadow commands. Do not run live
trading tools with real orders unless explicitly intended.

## 1. System Requirements

Recommended baseline:

```text
OS: Ubuntu 22.04+ or similar Linux
Python: 3.12+
Disk: enough for runtime data, at least tens of GB for long paper/shadow runs
Network: stable websocket connectivity
```

Install base packages if needed:

```bash
sudo apt-get update
sudo apt-get install -y git python3.12 python3.12-venv python3-pip
```

If `python3.12` is not available from the default package repo, install a
Python 3.12 build by your normal server method before continuing.

## 2. Clone Or Pull The Repo

Fresh clone:

```bash
cd /root
git clone <repo-url> OrderBook_Trading
cd /root/OrderBook_Trading
```

Existing checkout:

```bash
cd /root/OrderBook_Trading
git pull --ff-only
```

Do not run destructive git commands on the server. Runtime files and `.env` are
local-only.

## 3. Create The Virtualenv

```bash
cd /root/OrderBook_Trading
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip setuptools wheel
.venv/bin/python -m pip install -e .
```

Verify package import:

```bash
.venv/bin/python - <<'PY'
import orderbook_trading
print("orderbook_trading import OK")
PY
```

Run tests:

```bash
.venv/bin/python -m pytest
```

Expected current result after the latest workstream:

```text
98 passed
```

If the count changes because tests were added later, use pass/fail status rather
than the exact number.

## 4. Configure `.env`

Create `/root/OrderBook_Trading/.env` only on the server. Do not commit it.

```bash
cd /root/OrderBook_Trading
chmod 700 .
touch .env
chmod 600 .env
```

Template:

```bash
# Hyperliquid mainnet
HYPERLIQUID_PRIVATE_KEY=
HYPERLIQUID_ACCOUNT_ADDRESS=

# Hyperliquid testnet
HYPERLIQUID_TESTNET_PRIVATE_KEY=
HYPERLIQUID_TESTNET_ACCOUNT_ADDRESS=

# Binance mainnet
BINANCE_API_KEY=
BINANCE_API_SECRET=

# Binance testnet
BINANCE_TESTNET_API_KEY=
BINANCE_TESTNET_API_SECRET=
```

Notes:

- Hyperliquid/Binance authenticated smoke or live tools require `.env`.
- Public-data paper and shadow collection generally do not need private keys.
- Never paste `.env` contents into logs, tickets, or prompts.

## 5. Runtime Directories And Git Safety

Runtime output is written under `runtime/` and is gitignored.

Important runtime locations:

```text
runtime/paper_runs/
runtime/paper_experiments/
runtime/shadow_runs/
runtime/binance_shadow_runs/
runtime/watchdog/paper/
runtime/watchdog/shadow/
```

Verify ignore rules:

```bash
grep -n "runtime/" .gitignore
grep -n ".venv/" .gitignore
```

Do not push runtime data. It can be large and may contain local operational
metadata.

## 6. Basic Health Check

Check no old paper process is running before starting a new campaign:

```bash
pgrep -af "orderbook_trading.apps.(hyperliquid_multi_paper|paper_run_watchdog)" || true
```

Check current git changes:

```bash
git status --short
```

If code was changed on the server, run tests before starting long experiments:

```bash
.venv/bin/python -m pytest
```

## 7. Start The Current BRENTOIL Paper Campaign

Current research campaign:

```text
symbol: xyz:BRENTOIL
venue: Hyperliquid
maker_fee_bps: 0.29
taker_fee_bps: 0.86
profile: hyperliquid_hip3_wide.setup_gate_mode=flow_book
target: 200 fills per run
```

Run 1: sticky unlimited control.

```bash
PAPER_OUTPUT_ROOT=/root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2 \
PAPER_MAKER_FEE_BPS=0.29 \
PAPER_TAKER_FEE_BPS=0.86 \
PAPER_TARGET_FILLS_PER_SYMBOL=200 \
PAPER_STRATEGY_OVERRIDES='allow_aggressive_entries=false;hold_passive_entries_until_toxic=true;max_order_age_ms=3000' \
PAPER_PROFILE_OVERRIDES='hyperliquid_hip3_wide.setup_gate_mode=flow_book' \
./scripts/start_paper_background.sh xyz:BRENTOIL
```

Run 2: sticky soft guard, 15 minute max hold.

```bash
PAPER_OUTPUT_ROOT=/root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m \
PAPER_MAKER_FEE_BPS=0.29 \
PAPER_TAKER_FEE_BPS=0.86 \
PAPER_TARGET_FILLS_PER_SYMBOL=200 \
PAPER_STRATEGY_OVERRIDES='allow_aggressive_entries=false;hold_passive_entries_until_toxic=true;max_order_age_ms=3000;max_position_holding_ms=900000;exit_adverse_ticks=100;exit_on_toxic_regime=true' \
PAPER_PROFILE_OVERRIDES='hyperliquid_hip3_wide.setup_gate_mode=flow_book' \
./scripts/start_paper_background.sh xyz:BRENTOIL
```

Run 3: sticky soft guard, 30 minute max hold.

```bash
PAPER_OUTPUT_ROOT=/root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m \
PAPER_MAKER_FEE_BPS=0.29 \
PAPER_TAKER_FEE_BPS=0.86 \
PAPER_TARGET_FILLS_PER_SYMBOL=200 \
PAPER_STRATEGY_OVERRIDES='allow_aggressive_entries=false;hold_passive_entries_until_toxic=true;max_order_age_ms=3000;max_position_holding_ms=1800000;exit_adverse_ticks=120;exit_on_toxic_regime=true' \
PAPER_PROFILE_OVERRIDES='hyperliquid_hip3_wide.setup_gate_mode=flow_book' \
./scripts/start_paper_background.sh xyz:BRENTOIL
```

Each command prints a run directory. Save those paths for the watchdog command.

## 8. Start Watchdog For Paper Runs

After starting the three runs, start one watchdog over the printed run
directories:

```bash
PAPER_WATCHDOG_POLL_SECONDS=60 \
PAPER_WATCHDOG_HEALTH_STALE_SECONDS=180 \
PAPER_WATCHDOG_DATA_STALE_SECONDS=300 \
PAPER_WATCHDOG_AUTO_RESTART=1 \
PAPER_WATCHDOG_RESTART_COOLDOWN_SECONDS=120 \
./scripts/start_paper_watchdog.sh \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2/<RUN_TIMESTAMP> \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m/<RUN_TIMESTAMP> \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m/<RUN_TIMESTAMP>
```

The start script prints:

```text
PID
Log file
PID file
```

Keep the PID file path. Example from the current campaign:

```text
runtime/watchdog/paper/20260505T081409Z.pid
```

## 9. Check Status

List active processes:

```bash
pgrep -af "orderbook_trading.apps.(hyperliquid_multi_paper|paper_run_watchdog)" || true
```

Check watchdog:

```bash
./scripts/status_paper_watchdog.sh /root/OrderBook_Trading/runtime/watchdog/paper/<WATCHDOG_PID_FILE>
```

Check a paper run:

```bash
./scripts/status_paper_background.sh /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2/<RUN_TIMESTAMP>
```

Healthy signs:

```text
Status: running
health.json exists
decisions increasing
book_events/trade_events increasing
gateway_errors not exploding
record_root_bytes increasing but within disk budget
```

For this campaign, watch:

```text
entry_fills
exit_fills
completed_trades
net_pnl
realized_pnl
unrealized_pnl
position_qty
forced_flatten_fills
last_regime
last_action
```

## 10. Stop Runs Safely

Always stop watchdog first so it does not restart runs you are trying to stop:

```bash
./scripts/stop_paper_watchdog.sh /root/OrderBook_Trading/runtime/watchdog/paper/<WATCHDOG_PID_FILE>
```

Then stop each run:

```bash
./scripts/stop_paper_background.sh /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2/<RUN_TIMESTAMP>
./scripts/stop_paper_background.sh /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m/<RUN_TIMESTAMP>
./scripts/stop_paper_background.sh /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m/<RUN_TIMESTAMP>
```

Wait a few seconds and verify:

```bash
pgrep -af "orderbook_trading.apps.(hyperliquid_multi_paper|paper_run_watchdog)" || true
```

If a known project watchdog ignores SIGTERM and would restart stopped runs, kill
only the confirmed watchdog PID:

```bash
kill -9 <paper_watchdog_pid>
```

Do not kill unrelated Python processes.

## 11. Analyze Finished Paper Runs

Run report with markout horizons:

```bash
.venv/bin/python -m orderbook_trading.apps.analyze_paper_runs \
  --markout-horizons 0.1,0.5,1,2,3,5,10,30,60,120,180,300 \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_unlimited_v2/<RUN_TIMESTAMP> \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_15m/<RUN_TIMESTAMP> \
  /root/OrderBook_Trading/runtime/paper_experiments/brentoil_sticky_soft_guard_30m/<RUN_TIMESTAMP>
```

Compare:

```text
completed_trades
entry_fills / entry_submitted
net_pnl
avg_net_pnl
fees
win_rate
holding_ms distribution
exit_action counts
entry_cancel_reason_counts
markout avg_net_ticks
health net including unrealized
forced_flatten_fills
```

Do not evaluate a hold strategy only from closed trades. Also inspect current or
final mark-to-market PnL and open position behavior.

## 12. Shadow Runs

Hyperliquid shadow example:

```bash
SHADOW_TARGET_ENTRIES_PER_SYMBOL=100 \
SHADOW_MAX_RECORD_ROOT_MB=2048 \
./scripts/start_shadow_background.sh xyz:BRENTOIL xyz:CL
```

Binance USDC perp shadow example:

```bash
BINANCE_SHADOW_MAKER_FEE_BPS=0.0 \
BINANCE_SHADOW_TAKER_FEE_BPS=4.0 \
BINANCE_SHADOW_TARGET_ENTRIES_PER_SYMBOL=100 \
BINANCE_SHADOW_MAX_RECORD_ROOT_MB=2048 \
./scripts/start_binance_shadow_background.sh ETHUSDC SOLUSDC
```

See:

```text
docs/operator_runbook.md
docs/tools_manual.md
docs/developer_tools.md
docs/session_handoff_prompt.md
```

## 13. Authenticated Smoke Tests

Hyperliquid testnet smoke:

```bash
.venv/bin/python -m orderbook_trading.apps.hyperliquid_smoke_test \
  --testnet \
  --coin BTC \
  --place-post-only
```

Binance testnet smoke:

```bash
.venv/bin/python -m orderbook_trading.apps.binance_smoke_test \
  --testnet \
  --symbol ETHUSDC
```

Use tiny sizes. Testnet balances and symbol rules can change.

## 14. Troubleshooting

Missing `.venv`:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e .
```

Wrong Python:

```bash
.venv/bin/python --version
```

No status file yet:

```text
Wait 10-30 seconds after start. Health files are written periodically.
```

Watchdog says stopped:

```text
Inspect watchdog log, then check whether target fills were reached or a run
exited cleanly with summary.json.
```

Runtime too large:

```bash
du -sh runtime/*
```

Clean only after analysis. Remove whole old run directories, not individual
files inside active runs.

## 15. Server Handoff Checklist

Before leaving a server to run unattended:

- `pgrep` shows only expected paper/shadow/watchdog processes.
- Watchdog status is OK.
- `health.json` updates for every active run.
- Disk has enough free space.
- `.env` exists only if authenticated tools are needed.
- Current run dirs and watchdog PID file are written down.
- Runtime data is not staged in git.

