# Binance ETHUSDC Stale Audit

This note records the first-pass stale audit for the current Binance control run:

- run: `runtime/binance_shadow_runs/20260422T134915Z`
- symbol: `ETHUSDC`

The purpose is to answer one question before changing `stale_after_ms`:

> Is Binance `STALE` mostly caused by real data-health issues, missing book state, or by the way freshness is currently computed?

## Snapshot used

The audit was run on the live run while it was still collecting.

At audit time:

- decisions in `health.json`: `214,334`
- entries in `health.json`: `14`
- `stale_decisions` in `health.json`: `102,583`

The larger file-level counts used below were taken directly from `features.ndjson` and `market.ndjson` at the same time window.

## First-pass findings

### 1. `STALE` is almost entirely latency-based

From `features.ndjson`:

- total rows inspected: `229,445`
- stale due to `latency_ms > 2000`: `107,315`
- stale due to missing best bid/ask: `1`
- stale due to missing spread ticks with book present: `0`

So the current Binance stale problem is **not** primarily:

- missing spread
- missing best bid/best ask
- crossed book contamination

It is overwhelmingly the latency/freshness path.

### 2. Book-event cadence is much slower than trade-event cadence

From `market.ndjson`:

- book recv-gap median: `2173 ms`
- book recv-gap p95: `5158 ms`
- book recv-gap p99: `25030 ms`
- book gaps greater than `2000 ms`: `6705`

- trade recv-gap median: `79 ms`
- trade recv-gap p95: `340 ms`
- trade recv-gap p99: `1923 ms`

This means the run is seeing:

- frequent trades
- comparatively sparse book refreshes

That combination explains why many trade-triggered evaluations see the book as stale.

### 3. `recv_ts - exchange_ts` is very different for book vs trade events

From `market.ndjson`:

- all events median `recv_ts - exchange_ts`: `7563 ms`
- book events median `recv_ts - exchange_ts`: `100 ms`
- trade events median `recv_ts - exchange_ts`: `9678.5 ms`

This strongly suggests the freshness path is mixing different time bases:

- strategy evaluation uses `exchange_ts`
- feature latency uses `book.last_recv_ts`

Those are not the same clock domain.

## Likely root issue

Current path:

- `StrategyEngine.on_book_snapshot(...)` calls `evaluate(snapshot.exchange_ts)`
- `StrategyEngine.on_trade(...)` calls `evaluate(trade.exchange_ts)`
- `FeatureEngine.compute(...)` sets:
  - `latency_ms = now_ts - book.last_recv_ts`

So `latency_ms` is currently computed as:

- exchange-time of the triggering event
- minus local receive-time of the latest book update

That is very likely the wrong freshness basis.

At minimum, it means `latency_ms` is not a pure local "how old is my current book?" measure.

## What this audit does and does not prove

This audit **does prove**:

- Binance `STALE` is overwhelmingly a freshness-path issue
- it is not mainly a missing-book / missing-spread issue
- book update cadence relative to trade cadence is a real contributor
- current latency logic deserves code-level review before changing thresholds

This audit **does not yet prove**:

- whether the fix should be `recv_ts`-based freshness
- whether separate book-freshness and trade-freshness clocks are needed
- whether Binance depth handling itself is under-delivering updates

## Recommended next test

Before changing `stale_after_ms`, test one controlled variant:

1. compute freshness using receive-time (`recv_ts`) rather than event exchange-time
2. keep all other policy logic unchanged
3. replay / compare on the same baseline pack

Only after that should we decide whether:

- the stale path is a pure bug
- the stale path is structurally correct but too strict
- or Binance book cadence requires a different venue-profile treatment
