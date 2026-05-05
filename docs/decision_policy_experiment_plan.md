# Decision Policy Experiment Plan

This document defines how to modify the decision system in isolated steps and measure each change without losing attribution.

It also answers whether old recordings can be reused.

## Short Answer On Old Data

Yes, old data is useful.

Existing recordings can already be replayed through the current engine because the repository stores:

- `market.ndjson`
- `features.ndjson`
- `decisions.ndjson`

Most importantly, `ReplayEngine` replays from `market.ndjson` and recomputes features and decisions with the current code. That means old recordings are valid for offline A/B testing of decision-policy changes.

What old data is good for:

- testing new regime policy on the same market stream
- testing new setup gates on the same market stream
- testing new passive versus aggressive policy on the same market stream
- comparing action counts, regime mix, and replay-derived markouts before collecting new live data

What old data is not enough for:

- validating transport or feed freshness fixes
- validating recorder, monitor, or watchdog behavior
- proving a change generalizes to new market conditions
- eliminating overfitting risk

Conclusion:

- use old data first for offline replay
- use new shadow data second for prospective confirmation

## Measurement Principle

Each experiment should change one cause at a time.

For every step:

1. freeze a baseline replay result on a fixed recording set
2. apply one code change only
3. replay the same recording set
4. compare output
5. only if the change is directionally good, run fresh shadow on a shortlist

This is the only way to know which change helped.

## Baseline Datasets

Use a frozen baseline pack built from recordings that already exist in `runtime/`.

Recommended logical groups:

1. Binance liquid major control
   - `ETHUSDC`
2. Hyperliquid liquid major negative control
   - `ETH`
3. Hyperliquid wide-spread research case
   - `xyz:CL`
4. Optional weak or drop candidate
   - `xyz:BRENTOIL`

Use the aggregate tools already in the repo for restarted run chains.

Relevant tools:

- `src/orderbook_trading/apps/aggregate_shadow_runs.py`
- `src/orderbook_trading/apps/analyze_shadow_recording.py`
- `src/orderbook_trading/apps/compare_shadow_runs.py`

## Metrics To Compare In Every Step

Every experiment should compare at least:

- total entries
- passive entries
- aggressive entries
- `NO_TRADE` count
- regime distribution
- expected net markout at `100ms`, `500ms`, `1s`, `2s`
- net-positive rate
- median spread of accepted entries
- score distribution of accepted entries

If a change increases entries but destroys expected net markout, it is not a good change.

## Experiment Order

## Step 0: Baseline Freeze

Goal:

- create a stable baseline from existing recordings before changing policy

Action:

- run aggregate and replay summaries on the frozen baseline pack
- save the JSON outputs under a dedicated analysis directory

Expected output:

- one before-state reference for all later comparisons

No new shadow collection needed yet.

## Step 1: Aggressive Path Reachability Review

Goal:

- confirm and fix the likely mismatch between score range and `aggressive_entry_score`

Why first:

- if the aggressive branch is unreachable, all later comparisons are distorted

Change:

- inspect score ceiling and either:
  - reduce `aggressive_entry_score` to a reachable range
  - or explicitly redesign the aggressive trigger

Rules:

- do not change anything else in this step

Measurement:

- replay old recordings
- measure whether aggressive actions now appear
- confirm aggressive expected net is not obviously destructive

Fresh shadow:

- only if replay shows aggressive entries appearing in a controlled way

## Step 2: Remove `BALANCED` Hard Block

Goal:

- test whether `BALANCED` is suppressing too much tradable time

Preferred first variant:

- remove `BALANCED` from hard blocks
- keep `TOXIC`, `ILLIQUID`, and `STALE` blocked

Alternative conservative variant:

- allow `BALANCED` as passive-only

Rules:

- do not yet relax setup conjunction
- do not yet change fill-probability gate

Measurement:

- replay old recordings
- check entry count change
- check whether improvement comes mainly from `Binance ETHUSDC` and `Hyperliquid ETH`
- confirm `expected_net` does not collapse

Fresh shadow:

- yes, if replay looks positive
- shortlist:
  - `ETHUSDC`
  - `Hyperliquid ETH`
  - `xyz:CL`

## Step 3: Introduce Venue Profiles

Goal:

- stop using one global policy for all symbol classes

Profiles:

1. Binance liquid majors
2. Hyperliquid liquid majors
3. Hyperliquid wide-spread HIP-3

Parameters that should move into profiles first:

- `max_spread_ticks`
- `stale_after_ms`
- maker and taker fees
- `min_fill_prob_passive`
- `passive_entry_score`
- `aggressive_entry_score`
- `score_to_expected_move_ticks`

Important note:

- for wide-spread HIP-3 symbols, replace an absolute spread cap with a profile-aware rule as soon as practical
- a rolling-median spread multiple is preferable to a single global number

Measurement:

- replay old recordings first
- verify `xyz:CL` no longer spends most of its life in structural `ILLIQUID`
- verify `ETHUSDC` and liquid majors are not harmed by the profile split

Fresh shadow:

- yes, after replay
- focus on:
  - `ETHUSDC`
  - `xyz:CL`
  - `Hyperliquid ETH`

## Step 4: Reduce Passive Fill Probability Veto Power

Goal:

- make passive mode less dependent on a hard threshold from an MBP/L2 estimator

First variant:

- keep fill probability inside expected-value math
- remove or lower its role as an independent hard gate

Do not:

- loosen multiple other gates in the same patch

Measurement:

- replay old recordings
- compare passive-entry count
- compare expected net at `1s` and `2s`
- check whether passive entries become materially more common on:
  - `ETHUSDC`
  - `xyz:CL`

Fresh shadow:

- yes, if replay improves or at least preserves expected net

## Step 5: Relax The Setup Conjunction

Goal:

- test whether the 4-way `AND` is unnecessarily suppressing valid setups

Variants:

1. move from `4-of-4` to `3-of-4`
2. or remove the setup boolean gate and rely on score plus execution economics

Important:

- test only one variant first

Measurement:

- replay old recordings
- compare action count, score distribution, and expected net
- reject the change if it only creates many low-score entries

Fresh shadow:

- yes, after replay

## What We Should Not Change Early

Do not change these in the first pass:

- feature formulas
- score weights
- multiple gates at once
- per-symbol thresholds
- watchdog and runtime supervision unless a specific operational issue is found

Those changes would make attribution harder and increase overfitting risk.

## Recommended Evaluation Protocol

For each accepted policy change:

1. replay baseline pack with old code
2. replay baseline pack with new code
3. compare the delta
4. if acceptable, run a fresh shadow campaign
5. compare fresh shadow to both:
   - old frozen replay baseline
   - previous live shadow generation

This two-stage process is important:

- old data gives controlled A/B comparison
- new data tests whether the improvement survives fresh market conditions

## Decision Table

Use this rule for go or no-go after each step:

- If entries increase and expected net improves or stays stable, keep the change.
- If entries increase but expected net clearly worsens, reject the change.
- If replay improves but fresh shadow does not, mark the change as unstable and do not stack more loosenings on top of it.
- If a change only helps one profile class, keep it profile-scoped instead of making it global.

## Proposed Immediate Sequence

The next work sequence should be:

1. document and freeze baseline outputs
2. fix aggressive reachability
3. re-measure on old recordings
4. relax `BALANCED` hard block
5. re-measure on old recordings
6. add venue profiles
7. re-measure on old recordings
8. run fresh shadow on shortlist
9. only then consider passive fill-gate relaxation and setup-gate relaxation

This order is meant to maximize learning while minimizing confounded results.
