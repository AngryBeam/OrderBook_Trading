# Decision Policy Review

This document synthesizes external review feedback from:

- [claude.md](temp/claude.md)
- [gemini.md](temp/gemini.md)
- [gpt54pro.md](temp/gpt54pro.md)

It compares those opinions against the current implementation and the shadow-run evidence already collected in this repository.

## Scope

The focus here is not feature math or market connectivity. The focus is the current decision policy:

- regime classification
- setup gating
- passive versus aggressive mode selection
- venue and symbol-class configuration policy

## Current System Facts

These points are verified directly from the codebase:

- `BALANCED` is the fallback regime when no continuation or absorption rule fires.
- `SignalEngine` hard-blocks `TOXIC`, `BALANCED`, `ILLIQUID`, and `STALE`.
- `long_setup` and `short_setup` each require a 4-way boolean `AND`:
  - imbalance
  - microprice skew
  - OFI sign
  - AVI threshold
- passive execution requires all of:
  - fill probability threshold
  - fill ETA versus opposing depletion timing
  - score threshold
  - passive edge beating aggressive edge
  - passive edge positive
- `max_spread_ticks` and `stale_after_ms` are currently global defaults.
- `aggressive_entry_score = 2.0` while the current score construction appears capped below that level in normal operation.

Files:

- `src/orderbook_trading/strategy/regime_classifier.py`
- `src/orderbook_trading/strategy/signal_engine.py`
- `src/orderbook_trading/settings.py`

## What The External Reviews Agree On

All three reviewed opinions converge on the same main diagnosis:

- the primary issue is architecture and policy
- the secondary issue is venue-profile design
- per-symbol tuning is not the right first move

This matches the observed shadow data:

- `Binance ETHUSDC` is frequently blocked by `STALE` and `BALANCED`
- `Hyperliquid BTC` and `ETH` are heavily blocked by `BALANCED`
- `Hyperliquid xyz:CL` and `xyz:BRENTOIL` are dominated by `ILLIQUID`, largely because a global spread threshold is being applied to wide-spread instruments

## Findings We Should Treat As Strong

### 1. `BALANCED` should not remain a hard `NO_TRADE` block

This is the most consistent and best-supported recommendation.

Reason:

- `BALANCED` is currently a residual label, not a diagnosed hazard state
- it mostly means "the strongest continuation or absorption template did not fire"
- hard-blocking it means the system rejects large amounts of tradable time before score and execution logic even get a chance to work

The strongest candidate replacement is:

- remove `BALANCED` from the hard-block set
- or, more conservatively, allow `BALANCED` to be `passive-only`

### 2. The current setup gate is over-filtering

The current setup requires all four directional conditions simultaneously. This is likely too strict for noisy MBP/L2 data and duplicates information already used by the score.

This is especially important because:

- the regime layer already uses a similar conjunction for continuation labels
- the score layer then reuses the same features continuously
- the execution layer then gates a third time

So the pipeline is not filtering once. It is filtering the same idea repeatedly.

### 3. Venue and symbol-class profiles are missing

Global settings are being applied to incompatible instrument classes.

Examples:

- `max_spread_ticks = 2.0` is plausible for Binance ETHUSDC and some liquid crypto majors
- the same number is structurally wrong for `xyz:CL` and `xyz:BRENTOIL`
- `stale_after_ms = 2000` may be acceptable for some venues and wrong for others
- a single `score_to_expected_move_ticks` mapping across all venues and symbol classes is hard to justify

This should be fixed at the profile level before any serious per-symbol tuning.

### 4. Passive fill probability is too strong as a hard gate

On MBP/L2, fill probability is estimated, not observed truth. Using `min_fill_prob_passive` as a hard pass/fail condition likely suppresses too many passive opportunities.

A more defensible design is:

- let fill probability stay inside expected-value calculations
- reduce or remove its role as a separate hard gate

### 5. The aggressive branch likely has a structural mismatch

This is the most important code-level finding from the review round.

The current score composition appears to top out around `1.70` before penalties:

- imbalance contribution: `0.30 * 2.0 = 0.60`
- microprice contribution: `0.20 * 2.0 = 0.40`
- OFI contribution: `0.20 * 1.0 = 0.20`
- AVI contribution: `0.15 * 2.0 = 0.30`
- depletion contribution: `0.10 * 2.0 = 0.20`

Total: about `1.70`

Current default:

- `aggressive_entry_score = 2.0`

That means aggressive execution may be effectively unreachable under the present design. This is not a tuning preference. It is a likely policy bug or threshold mismatch.

## Findings We Should Treat With More Caution

### 1. Do not immediately lower many thresholds together

The external reviewers are directionally right that the system is over-constrained, but changing multiple gates at once would destroy attribution.

If we loosen:

- `BALANCED`
- setup conjunction
- fill-probability gate
- spread profile

in the same patch, we will not know which change caused any improvement or regression.

### 2. Do not touch feature formulas yet

There is not enough evidence that the metric formulas themselves are the main problem.

At this stage:

- OFI
- AVI
- microprice
- imbalance
- depletion timing

should be treated as stable enough to keep while fixing policy around them.

### 3. Be careful with `STALE`

The `STALE` rate on `Binance ETHUSDC` is too high to casually interpret as a market property.

It could mean:

- the stale threshold is too tight for that feed path
- there is a feed/collector timing issue
- there is a recorder or market-state freshness issue

So `STALE` must be reviewed, but not simply loosened globally without checking the data path.

## Synthesis: What We Should Accept Now

The following conclusions are strong enough to use as the working plan:

1. The main blocker is policy, not lack of alpha generation.
2. The next blocker is missing profile separation across venue and symbol class.
3. `BALANCED` should stop being a hard block in its current form.
4. Passive fill probability should have less veto power on MBP/L2.
5. The aggressive branch needs an explicit reachability review before anything else.
6. Per-symbol tuning should wait until the policy and profile layers are corrected.

## Working Strategy Classes

The most reasonable split at this stage is:

1. Binance liquid majors
2. Hyperliquid liquid majors
3. Hyperliquid wide-spread HIP-3 instruments

Examples from current research:

- Binance liquid majors: `ETHUSDC`
- Hyperliquid liquid majors: `BTC`, `ETH`, `HYPE`, `SOL`
- Hyperliquid wide-spread HIP-3: `xyz:CL`, `xyz:BRENTOIL`

This split should drive:

- spread policy
- stale policy
- fee assumptions
- passive score thresholds
- passive fill modeling assumptions
- expected-move calibration

## Working Interpretation Of Existing Shadow Results

The current evidence still points to the same shortlist:

- strongest current candidate: `Binance ETHUSDC`
- most interesting wide-spread research case: `Hyperliquid xyz:CL`
- likely deprioritize: `Hyperliquid xyz:BRENTOIL`
- currently unattractive under present economics: `Hyperliquid ETH`
- inconclusive because of zero entries: `Hyperliquid BTC`, `HYPE`, `SOL`

This ranking should not be interpreted as final truth about the symbols themselves. It reflects the current policy stack.

## Review Conclusion

The external reviews are useful and directionally aligned with the code and shadow evidence already in this repo.

The main value from this review round is not a set of final parameter values. The main value is a clarified redesign order:

1. fix structural mismatches
2. separate strategy profiles by venue and symbol class
3. re-measure on old recordings first
4. only then run new shadow campaigns
5. only after that consider per-symbol tuning
