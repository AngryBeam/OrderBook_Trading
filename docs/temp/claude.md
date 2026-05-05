# Architecture Review: Order-Book Decision System

## 1. Primary problem classification

**This is mainly an architecture/policy problem, with a secondary venue-profile design problem. Per-symbol tuning is a distant third and should not be touched yet.**

Evidence from your own numbers:

- The BALANCED bucket alone is 35–57% of decisions on the four liquid symbols. BALANCED is a *fallback* state in `RegimeClassifier.classify`, not a diagnosed state. You are hard-blocking on "none of my positive patterns fired," which is a policy choice, not a market fact.
- ETHUSDC shows **STALE 44.7%**. That is not a market regime, that is a data-freshness policy with `stale_after_ms=2000` applied uniformly. This is architecture.
- xyz:CL and xyz:BRENTOIL are **ILLIQUID 75.9% and 88.9%** purely because `max_spread_ticks=2.0` is global and their median spreads are 7 and 15 ticks respectively. That is a venue/profile design failure, not tuning — the rule is categorically wrong for those instruments, no amount of threshold nudging fixes it.
- The setup gate is a **4-way AND** of thresholded features. Even if each condition passes independently 50% of the time on the correct side, the joint probability is ~6%. Combined with the regime pre-filter, NO_TRADE dominance is the mathematically expected outcome.

Your hypothesis is **correct on the main point** (policy, especially BALANCED) but **understates the venue-profile issue** for xyz:CL / xyz:BRENTOIL, where the problem is not conservatism but a category error.

## 2. What should be reviewed as structural policy

These are not knobs, they are design decisions and should be changed deliberately, not swept:

1. **The meaning of BALANCED.** Currently it is "no pattern matched" and it is treated as "do not trade." Those two are conflated. They should be separated.
2. **Regime as hard gate vs. soft prior.** `SignalEngine.decide` treats `regime in {TOXIC, BALANCED, ILLIQUID, STALE}` as an absolute veto. This is a coarse boolean filter layered on top of a continuous score. One of the two should win, not both.
3. **The 4-condition AND setup.** `long_setup` and `short_setup` require imbalance, microprice, OFI, and AVI to all agree with threshold-passing magnitude. This is effectively a second regime classifier behind the first.
4. **Execution-mode selection as a third gate.** `choose_execution_mode` then imposes `score >= 1.2`, `passive_edge >= aggressive_edge`, `passive_edge > 0`, and `fill_prob >= 0.60` — any one of which can still produce NO_TRADE after both previous gates passed.
5. **Globality of spread, staleness, and fee assumptions.** These are coded as `StrategyConfig` scalars shared across Binance spot, HL perps majors, and HL HIP-3 wide-spread instruments. That is a profile design problem.
6. **Fill probability model on MBP data.** `min_fill_prob_passive=0.60` applied to an estimator built from aggregated L2 is structurally suspect; see section 6.

What is *not* structural and should not be rewritten: the individual metric formulas (OFI, AVI, microprice skew, ETD, imbalance), the scoring weights in `score_long`/`score_short`, and the reason-code plumbing. Those are fine.

## 3. Should BALANCED remain a hard NO_TRADE state?

**No.** This is your single highest-leverage change.

The reason BALANCED blocks so much is visible directly in `RegimeClassifier.classify`: it returns `"BALANCED"` as the final `else` when none of continuation/absorption patterns fire. It is a residual label, not a diagnosis. Hard-blocking it means "trade only when my four narrow patterns explicitly fire," which is strictly stricter than the setup gate that follows — redundantly so.

Replace it with one of these two designs:

**Option A (recommended, minimal change):** Remove BALANCED from the hard-block set. Let `SignalEngine.decide` rely on the setup gate and score thresholds, which already encode the same requirements more granularly. Concretely:

```python
if feat.regime in {"TOXIC", "ILLIQUID", "STALE"}:
    return SignalDecision("NO_TRADE", ...)
```

TOXIC, ILLIQUID, STALE are *diagnosed* states (spoof exceeded, spread too wide, data stale). BALANCED is not; it is absence of diagnosis.

**Option B (more work, better long-term):** Split BALANCED into `BALANCED_QUIET` (low book_speed, low aggressive volume, genuinely nothing happening) and `BALANCED_MIXED` (activity present but signals conflict). Hard-block the first, allow the second to proceed into the setup gate with a small score penalty (e.g., require `score >= 1.4` instead of `1.2`).

I would ship Option A first, measure, and only move to B if BALANCED_MIXED turns out to be systematically worse than BUY/SELL_CONTINUATION.

## 4. max_spread_ticks and stale_after_ms — scope

Neither should be global. Both should be **venue-class specific**, with a symbol-level override only for clearly anomalous instruments.

Evidence:

- `max_spread_ticks=2.0` is appropriate for ETHUSDC (median 1 tick) and HL BTC/ETH, but immediately disqualifies xyz:CL (median 7) and xyz:BRENTOIL (median 15). These are not "illiquid" in a tradable-edge sense; they are wider-tick instruments. The ILLIQUID label here is a measurement artifact.
- `stale_after_ms=2000` is likely fine for HL but suspicious for Binance ETHUSDC where 44.7% STALE is extreme. Either the feed on that run has a real latency/gap issue (infrastructure, not policy) or 2s is too tight for the snapshot cadence of that specific stream. Both possibilities deserve investigation before you tune.

Proposed structure:

```
profile: binance_liquid_spot        max_spread_ticks=2   stale_after_ms=2000
profile: hl_liquid_perp             max_spread_ticks=3   stale_after_ms=2500
profile: hl_hip3_wide_spread        max_spread_ticks=20  stale_after_ms=4000
```

With per-symbol override only when a symbol genuinely deviates from its class.

Also: for wide-spread instruments, `max_spread_ticks` is the wrong primitive. Use **spread as a multiple of rolling median spread** (e.g., "block if spread > 2× rolling median over last 5 minutes"). That is scale-invariant and survives regime changes without re-tuning.

## 5. Is the 4-condition setup gate too strict?

**Yes, and the deeper issue is that it is structurally redundant with the score.**

`long_setup` requires `imbalance_5 > 0.12`, `microprice_skew_ticks > 0.08`, `ofi_500ms > 0`, and `avi_500ms > 0.10`. But `score_long` already weighs exactly those four features (0.30, 0.20, 0.20, 0.15 respectively) plus depletion and penalties. You are checking the same features twice: once as a boolean AND, once as a weighted sum with a threshold.

The AND form also has a pathology: `ofi_500ms > 0` is a trivial sign check, while the other three are magnitude checks. One easy-to-satisfy condition mixed with three hard ones gives you the worst of both — noisy when OFI just barely crosses zero, brittle when any of the three magnitude checks is near its threshold.

Replacement I would use:

```python
def long_setup(self, feat):
    # Count corroborating signals, require a minimum confluence.
    votes = 0
    if (feat.imbalance_5 or 0.0) > self.cfg.imbalance_trigger: votes += 1
    if (feat.microprice_skew_ticks or 0.0) > self.cfg.microprice_skew_trigger_ticks: votes += 1
    if (feat.ofi_500ms or 0.0) > 0.0 and (feat.avi_500ms or 0.0) > self.cfg.avi_trigger: votes += 1
    if (feat.etd_ask_1_3_ms or float("inf")) < (feat.etd_bid_1_3_ms or float("inf")): votes += 1
    return votes >= 3  # was effectively 4-of-4
```

Or — cleaner — **drop the setup gate entirely** and rely on `score_long >= passive_entry_score` as the sole directional check. The score already encodes all four features with sensible weights. The setup gate is a relic.

Overfitting risk warning: if you do both (relax setup and lower score threshold), you will mechanically trade more, and you will not know which change produced the edge change. Do one at a time.

## 6. Is `min_fill_prob_passive=0.60` too strict on MBP data?

**Yes, structurally.** Here is the concrete argument:

On MBO data you can observe each order's queue position and estimate fill probability from the actual distribution of times-to-fill at a given queue depth. On MBP/aggregated L2 you cannot. Your `fill_prob_bid1_2s` is necessarily an inference from aggregated size deltas, cancels-vs-fills attribution (which you cannot directly separate on MBP), and assumed queue position. Every step of that chain is biased, and the combined estimator is typically **pessimistic** because you do not know where in the queue a synthetic order would sit and you cannot distinguish cancels ahead of you from cancels behind.

So asking for `p_fill >= 0.60` on an estimator that systematically underestimates fill probability by some unknown factor is asking the estimator to be wrong in your favor by a large margin. This is why LONG_PASSIVE almost never fires even when setup and score pass.

Options, in order of preference:

1. **Lower the threshold** to 0.35–0.45 and compensate by giving `passive_edge` a small built-in haircut (e.g., assume adverse_cost is 20% higher than you currently model). This tightens the *economic* criterion while loosening the *probability* criterion — which is the right direction when your probability estimator is noisy.
2. **Replace `p_fill >= threshold` with an expected-value criterion directly.** You already compute `edge_passive_long(p_fill, expected_move, adverse, cost, fee)`. Gate on `passive_edge > 0` and `passive_edge >= aggressive_edge` only. Let the probability contribute to EV and stop treating it as an independent filter.
3. **Calibrate the p_fill estimator** against actual queue-depletion observations in shadow mode. This is the right long-term answer but non-trivial on MBP.

I would do (2) immediately and (3) over the next weeks.

## 7. Changes most likely to increase trade frequency without destroying edge

Ranked by expected impact per unit risk:

1. **Remove BALANCED from hard-block.** Relies on the setup gate and score to do their job. High impact on HL BTC/ETH (53–57% BALANCED), medium on ETHUSDC.
2. **Switch `max_spread_ticks` to a venue-profile-aware value**, or better, to a rolling-median multiple. Fixes xyz:CL and xyz:BRENTOIL entirely.
3. **Drop the passive `p_fill >= 0.60` gate and rely on `passive_edge > 0`**. Lets passive fills happen when the *economics* are positive even if the *probability estimate* is uncertain.
4. **Investigate the 44.7% STALE on ETHUSDC** before adjusting `stale_after_ms`. This may be an infrastructure bug, not a policy one. If it *is* a policy issue, raise to 3000ms for that venue profile only.
5. **Relax the 4-of-4 setup AND to 3-of-4 confluence**, but only after (1)–(3) are measured. Otherwise you cannot attribute changes.

Things likely to increase frequency but **damage edge**:

- Lowering `passive_entry_score` below 1.0. The score is the core economic filter; below ~1.0 the `expected_move_ticks` in your edge formula (`score * 3.0`) gets too small to cover fees on HL majors (maker+taker round trip ~5.76 bps ≈ meaningful fraction of a tick at these prices).
- Lowering `aggressive_entry_score` below 1.8. Aggressive trades pay full spread + taker fee; the 2.0 threshold is defensible and I would leave it.
- Widening `spoof_toxic_threshold` above 0.70. TOXIC is a diagnosed state; loosening it is how you get adversely selected.

## 8. Keep / watch / drop

Based on shadow-run edge, not promise:

**Keep:**
- **Binance ETHUSDC** — entry_count 66, net +0.048 @1s, +3.200 @2s. The @2s number is striking but 66 entries is thin; keep and grow. The 0 bps maker fee is a structural advantage you should lean into; this symbol is where passive mode matters most.

**Watch:**
- **Hyperliquid xyz:CL** — raw +1.718 @1s but net −0.876 after fees/costs. This means the signal is real but the cost model is eating it. With maker fee 0.29 bps (cheap!) and 85 entries, if you can shift execution toward passive here, it may flip profitable. Do **not** drop yet; fix the ILLIQUID misclassification first and re-measure.
- **Hyperliquid xyz:BRENTOIL** — raw +0.684 @1s, net −1.988. Same story as CL but thinner (19 entries) and wider spread (15 ticks median). Watch but deprioritize.

**Drop (for now):**
- **Hyperliquid ETH** — 249 entries, net −3.011 @1s, raw +0.313. The raw edge is marginal, and 4 generations × ~62 entries each consistently produce negative net. Fees at 1.44/4.32 bps on a ~$3k instrument are ~0.4/1.3 ticks per side, which swamps the raw edge. This is not a tuning problem; the edge genuinely does not cover costs on this venue for this signal.
- **Hyperliquid BTC / HYPE / SOL** — 0 entries across 4 generations. Before dropping, confirm this is regime-blocking, not a feature pipeline issue. If regime distribution shows expected patterns but no entries, the setup gate is failing for a reason worth understanding (likely the 4-AND).

**Special flag on ETHUSDC STALE:** 44.7% STALE is either an infra problem or a misconfigured staleness threshold. Resolve before drawing conclusions from its edge numbers.

## 9. Separate profiles?

**Yes, three profiles, exactly along the lines you suggested.** This is the cleanest structural fix after the BALANCED change.

```
profile: binance_liquid_spot
  max_spread_ticks = 2
  stale_after_ms = 2500    # pending STALE investigation
  maker_fee_bps = 0.0
  taker_fee_bps = 4.0
  min_fill_prob_passive = 0.40   # passive is free, bias toward it
  passive_entry_score = 1.0      # lower bar, maker fee = 0

profile: hl_liquid_perp          # BTC, ETH, SOL, HYPE
  max_spread_ticks = 3
  stale_after_ms = 2500
  maker_fee_bps = 1.44
  taker_fee_bps = 4.32
  min_fill_prob_passive = 0.45
  passive_entry_score = 1.2       # current
  aggressive_entry_score = 2.2    # bump, aggressive is costly here

profile: hl_hip3_wide_spread     # xyz:CL, xyz:BRENTOIL
  max_spread_ticks = null         # use rolling-median multiple instead
  spread_multiple_of_median = 2.0
  stale_after_ms = 4000
  maker_fee_bps = 0.29
  taker_fee_bps = 0.86
  min_fill_prob_passive = 0.35    # wide spreads, passive more important
  passive_entry_score = 1.0       # fees are cheap, let passive through
  aggressive_entry_score = 1.8
```

These numbers are starting points derived from your fee/spread data, not optimized. They should be treated as hypotheses to measure, not settings to lock in.

Overfitting warning: with 5 symbols producing entries and 4 generations each, you have at most ~20 independent estimates of edge per symbol, and several have single-digit entries. Any profile-level number you pick now is essentially prior-based. **Do not** tune profile parameters on the data you already collected; use that data to validate direction-of-change only, and re-measure on fresh generations.

## 10. Prioritized action plan

### First 3 architecture/policy changes (do these, in order)

1. **Remove BALANCED from the hard-block set in `SignalEngine.decide`.** Keep TOXIC, ILLIQUID, STALE. This is a 1-line change with the largest expected impact on trade frequency across HL majors. Measure for at least 3 generations before doing anything else.
2. **Introduce the three venue profiles** and move `max_spread_ticks`, `stale_after_ms`, fees, `min_fill_prob_passive`, and score thresholds into them. For HIP-3 instruments, replace absolute `max_spread_ticks` with rolling-median-multiple logic. This is the fix for xyz:CL/xyz:BRENTOIL's 75–89% ILLIQUID.
3. **Decouple passive fill-probability from the pass/fail gate.** Gate passive execution purely on `passive_edge > 0 and passive_edge >= aggressive_edge`. Let `p_fill` flow into the EV computation but stop using it as an independent threshold. This unblocks LONG_PASSIVE/SHORT_PASSIVE on MBP data.

### First 3 tuning changes (only after the above are measured)

1. **Relax the 4-of-4 setup AND to 3-of-4 confluence** in `long_setup`/`short_setup`. Or remove the setup gate and rely on score alone. Pick one; do not do both.
2. **Lower `passive_entry_score` to 1.0** on `binance_liquid_spot` and `hl_hip3_wide_spread` profiles where maker fees are ≤ 0.29 bps. Leave HL liquid perps at 1.2.
3. **Investigate and tune `stale_after_ms` on Binance ETHUSDC.** If 44.7% STALE is real latency, this is an infra fix. If it is threshold-only, raise to 3000ms for that profile.

### Do NOT change yet

- **The score weights** in `score_long`/`score_short` (0.30/0.20/0.20/0.15/0.10). These are reasonable and touching them without more data is pure overfit.
- **The metric formulas** (OFI, AVI, microprice, ETD, imbalance). They are fine.
- **`aggressive_entry_score=2.0`** on HL liquid perps. Lowering this with taker fees at 4.32 bps is how you quietly bleed.
- **`spoof_toxic_threshold=0.70`**. TOXIC is diagnosed, not residual; leave it.
- **Per-symbol overrides.** You do not have enough entries per symbol to tune at that granularity without overfitting. Profiles first, symbols much later.

---

### One direct pushback on your hypothesis

You wrote: *"Secondary blockers are setup conjunction strictness and passive/cost gates."* I would reorder that: the passive/cost gate (specifically `min_fill_prob_passive=0.60` on MBP) is **not secondary** — it is why LONG_PASSIVE almost never fires even when regime and setup pass, and it is the gate most directly mismatched to your data type. Fix it at the same priority as BALANCED, not after.

Also: the xyz:CL / xyz:BRENTOIL ILLIQUID problem is not "secondary" either — it is a category error in your policy, and no amount of BALANCED reform will help those symbols. Treat the venue-profile introduction as co-equal with the BALANCED fix, not downstream of it.