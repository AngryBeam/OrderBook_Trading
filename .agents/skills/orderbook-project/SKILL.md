---
name: orderbook-project
description: >-
  Use when working in the OrderBook_Trading repository. This skill turns Codex
  into a project-specific architecture and implementation agent for a
  short-horizon order-book strategy. It treats docs/starter/blueprint.md as the
  primary spec, follows CLAUDE.md for change discipline, uses
  docs/starter/reuse_hyperliquid.md when extracting exchange connectivity from
  /root/MarketMaker_Spread, and keeps work aligned to the event-driven build
  order: local book, trade tape, rolling store, features, regime and signal,
  queue model, execution, risk, replay.
---

# OrderBook_Trading

Use this skill for work inside this repository.

The repository is currently spec-first. Treat it as an implementation blueprint, not an existing trading engine that should be refactored.

## Source of truth

Read these in this order when the task touches project behavior or architecture:

1. `../../../CLAUDE.md`
2. `../../../docs/starter/blueprint.md`
3. `../../../docs/starter/requirement.md`
4. `../../../docs/starter/reuse_hyperliquid.md`
5. `../../../docs/starter/reuse_hyperliquid_prompt.md`

Use the remaining starter files only as research history or tie-breakers:

- `../../../docs/starter/chat.md`
- `../../../docs/starter/ideal_draft.md`
- `../../../docs/starter/OpenRouter Chat Sun Apr 19 2026.json`

`blueprint.md` is the consolidated spec. Prefer it when earlier drafts disagree.

## Project model

This project is an event-driven short-horizon microstructure strategy with these core beliefs:

- executed flow matters more than displayed depth
- displayed liquidity is not trustworthy without add, cancel, fill, refill, and spoof context
- passive execution only makes sense if queue and fill timing are favorable
- replay and observability are first-class, not cleanup work
- MBP data implies estimation, not truth, for queue position, fill attribution, and order lifetime

The intended stack is:

1. data layer
2. feature layer
3. decision layer
4. execution layer
5. replay, risk, and monitoring

## Working rules

Before coding, identify the phase you are in and the exact verification target.

Keep architecture boundaries strict:

- market data and execution adapters do transport and venue normalization only
- metric functions are pure functions
- feature engines compute, but do not place orders
- execution and adapters own side effects
- risk logic blocks actions, but does not rebuild market state

Do not jump ahead. Build in this order unless the user explicitly redirects:

1. `LocalOrderBook`
2. `TradeTape`
3. `RollingWindowStore`
4. metric functions and `FeatureEngine`
5. `RegimeClassifier`
6. `SignalEngine`
7. `QueueEstimator`
8. `ExecutionManager` and order state machine
9. `RiskManager`
10. recorder and replay

If the repo still has only docs, default to scaffolding the minimum package and test structure that matches `blueprint.md` instead of inventing live-trading behavior.

## Implementation guardrails

Respect these constraints from the project docs:

- no candle-bar backtest shortcuts; validation must be tick or L2 replay oriented
- no speculative ML, portfolio allocation, cross-exchange arbitrage, or unrelated abstractions in V1
- no maker-first dogma; passive vs aggressive must compare fill ETA, opposing depletion timing, and expected edge
- urgent exits should prefer marketable limits before pure market, except explicit emergency logic
- if a feature is derived from MBP inference, label it clearly in code comments, logs, or docs as an estimate
- venue-specific rules matter: matching rule, post-only behavior, STP, hidden liquidity, tick, lot, notional, fees, and rate limits must be surfaced in configuration or adapter boundaries

## Hyperliquid reuse boundary

If a task involves reuse from `/root/MarketMaker_Spread`, keep the boundary clean.

Allowed reuse:

- transport and websocket connectivity
- REST/account queries
- signing and auth
- market-data parsing and normalization
- execution primitives
- symbol rules and minimal event models

Do not import market-making behavior:

- strategy logic
- analytics
- BFF or replay services from that repo
- pacing, inventory skew, protection policy, quote manager behavior
- runtime supervision and monitoring layers that encode MM assumptions

When reuse is requested, use `reuse_hyperliquid.md` as the scope filter.

## Verification expectations

Every change should map to a concrete check:

- book reconstruction: snapshot, delta, resync, no crossed book
- metrics: pure unit tests including zero division, missing quotes, empty windows, and out-of-order timestamps
- queue model: conservative FIFO assumptions and explicit parameterization of cancellation credit
- state machine: table-driven transition tests
- replay: deterministic runs with configurable latency and queue assumptions
- decisions: reason codes and component traces, not opaque scores

## Default deliverable style

When starting new implementation work in this repo, prefer:

1. typed data models
2. small pure functions for metrics
3. explicit state machines
4. config-backed thresholds
5. tests that prove the phase is complete

If a request is ambiguous, choose the smallest step that advances the official build order while preserving the architecture above.
