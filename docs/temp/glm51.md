# Technical Architecture Review: Order-Book Decision System

## 1. Main Problem Classification

**Architecture/policy (primary) + venue-profile design (secondary). Not per-symbol tuning.**

Your hypothesis is largely correct, but the root cause is deeper than "BALANCED is hard-blocked." The core issue is a **three-layer veto architecture where each layer independently re-checks the same signals, making the effective trade window near-zero.** The venue-profile problem (fee-tick mismatch, global spread thresholds) is the secondary killer that makes the few surviving entries unprofitable on Hyperliquid.

---

## 2. What Is Structural Policy vs. Ad Hoc Tuning

**Structural policy (must redesign, not tune):**

- **BALANCED as hard NO_TRADE fallback.** The classifier's default is BALANCED when no continuation/absorption pattern fires. Since continuation requires 5 strict conditions and absorption is immediately vetoed (see §3), BALANCED is the dominant state on any moderately active market. This is an architecture decision, not a parameter.

- **Triple-gating with redundant checks.** The regime classifier, setup gate, and execution-mode selection each independently veto. Worse, the setup gate's 4-condition conjunction is a *subset* of the continuation conditions in the regime classifier. This means they are not independent filters—they are the same filter applied twice.

- **Absorption regimes are dead code.** `BUY_ABSORPTION` requires `microprice_skew_ticks <= trigger` (per `regime_classifier.py` line ~48). But `long_setup` requires `microprice_skew_ticks > trigger`. These are contradictory. Absorption signals can pass the regime filter but will **always** fail the setup gate. The same contradiction exists for `SELL_ABSORPTION`. The 4.4% BUY_ABSORPTION on Binance produces zero trades because the setup gate vetoes every one.

- **Aggressive entry score is unreachable.** The maximum possible score from the additive model is ~1.70 (0.30×2.0 + 0.20×2.0 + 0.20×1.0 + 0.15×2.0 + 0.10×2.0 = 1.70). `aggressive_entry_score = 2.0` is literally impossible to reach. The aggressive execution path is dead code for every symbol.

**Ad hoc tuning (safe to adjust per symbol/venue):**
- `imbalance_trigger`, `avi_trigger`, `microprice_skew_trigger_ticks` are legitimate tuning knobs, but they cannot fix the structural redundancy.
- `min_fill_prob_passive`, `passive_entry_score` are tuning, but the 0.60 fill-prob threshold is a policy-level over-conservative decision given MBP/L2 data (see §6).

---

## 3. Should BALANCED Remain Hard NO_TRADE?

**No. Replace it with a conditional directional state.**

The current logic:
- If no 5-condition continuation or 3-condition absorption fires → BALANCED → hard block.
- This means: "unless the market is screaming in one direction with all 4-5 indicators aligned, don't trade."

For a short-horizon order-book strategy, this is over-conservative. The score system already captures partial alignment. BALANCED should become:

**Replace BALANCED with direction-tagged states:**

```
BALANCED_LONG:  score_long > score_short AND score_long >= 0.6
BALANCED_SHORT: score_short > score_long AND score_short >= 0.6
NEUTRAL:        |score| < 0.6  → still hard-block (no edge)
```

Then in execution-mode selection:
- `BALANCED_LONG/SHORT`: passive-only, `passive_entry_score >= 0.8` (lower than continuation's 1.2), tighter `max_order_age_ms`, smaller `base_order_qty`.
- `CONTINUATION`: keep current thresholds (passive 1.2, or aggressive if score >= 1.5—see §7).
- `NEUTRAL`: hard NO_TRADE.
- `TOXIC`, `STALE`: remain hard NO_TRADE.

This preserves the defense against noise entries while opening the massive BALANCED population to conditional trading.

**Overfitting risk:** Opening BALANCED will dramatically increase trade count. Mitigate by: (a) requiring higher minimum score than continuation, (b) passive-only, (c) smaller size, (d) monitor the edge on BALANCED entries separately before scaling.

---

## 4. Should `max_spread_ticks` and `stale_after_ms` Be Global, Venue-Class, or Symbol-Specific?

**Venue-class specific at minimum. Symbol-specific for edge cases.**

Evidence:

| Symbol | Median Spread | max_spread_ticks=2 | ILLIQUID % |
|--------|--------------|---------------------|------------|
| Binance ETH | 1 tick | ✅ Pass | ~0% |
| HL ETH | 1 tick | ✅ Pass | ~0% |
| HL CL | 7 ticks | ❌ Always blocked | 75.9% |
| HL BRENTOIL | 15 ticks | ❌ Always blocked | 88.9% |

A global `max_spread_ticks = 2.0` means CL and BRENTOIL are blocked ~76-89% of the time by design. This is not a per-symbol tuning issue—it's a venue-class mismatch. The system applies a liquid-major threshold to instruments that structurally trade wider.

**Proposed venue-class defaults:**

| Venue Class | max_spread_ticks | stale_after_ms | Rationale |
|-------------|-------------------|-----------------|-----------|
| Binance liquid majors | 2 | 1000 | High update rate, tight spreads |
| HL liquid majors | 2 | 1500 | Slightly slower feed |
| HL HIP-3 (CL, BRENTOIL) | 8-10 | 3000 | Structurally wide, thinner feed |

**But:** The 44.7% STALE on Binance ETHUSDC is alarming. Binance ETHUSDC updates at sub-100ms intervals. At stale_after_ms = 2000, you'd need to miss 20+ updates. This suggests a data pipeline bottleneck in the shadow-run infrastructure, not a parameter problem. Investigate the feed latency before adjusting the threshold. If the feed truly has 2+ second gaps, the shadow run is broken and the data is unreliable.

---

## 5. Is the 4-Condition Setup Gate Too Strict?

**Yes. It is both too strict AND structurally redundant with the regime classifier.**

Redundancy analysis:
- `long_continuation` (regime) = conditions A ∩ B ∩ C ∩ D ∩ E (4 features + ETD comparison)
- `long_setup` (signal engine) = A ∩ B ∩ C ∩ D (same 4 features)

If regime = BUY_CONTINUATION, setup is **guaranteed** to pass (subset). If regime = BUY_ABSORPTION, setup is **guaranteed** to fail (contradictory on microprice). The setup gate does zero useful work beyond the regime classifier for the non-blocked regimes.

**Proposed replacement: Eliminate the setup gate. Use the score as the sole entry filter after regime passes.**

Rationale:
- The score is already a weighted combination of the same 4 features plus depletion edge, minus spoof/absorption penalties.
- The setup gate demands perfect 4-way alignment; the score allows partial alignment with proportional confidence.
- Removing the setup gate and relying on score thresholds gives you a continuous dial instead of a binary cliff.

Concrete rule:
```
if regime in {STALE, TOXIC}: hard NO_TRADE
if regime in {ILLIQUID}: conditional (see §4 venue-class spread limits)
if regime in {NEUTRAL}: hard NO_TRADE (|score| < 0.6)
otherwise:
    passive allowed if score >= passive_entry_score
    aggressive allowed if score >= aggressive_entry_score
```

If you want to preserve some multi-signal requirement as a guard, use a **soft conjunction**: require at least 2 of the 4 conditions (imbalance, microprice, OFI, AVI) to fire, in addition to score. This is much less restrictive than requiring all 4 while still preventing single-feature noise entries.

---

## 6. Is `min_fill_prob_passive = 0.60` Too Strict for MBP/L2?

**Yes. This is over-conservative given the data source.**

With MBP/L2 data (no MBO), you cannot observe your queue position. Your `fill_prob_bid1_2s` estimate is derived from aggregate book turnover, not from your actual position in the queue. This estimate is:

1. **Biased upward** when you're near the back of the queue (you see volume but aren't in line).
2. **Biased downward** when you're near the front but book turnover is slow (low volume but you're next).
3. **Noisy** because L2 can't distinguish between orders that cancel before reaching your level vs. orders that would fill you.

With MBO, you could compute precise queue position and a reliable fill probability. Without it, a 0.60 threshold is treating a rough estimate as a precise gate. This means you're frequently rejecting entries where the true fill probability is 0.40-0.55 but your estimate is noisy, and accepting entries where the estimate says 0.60+ but the true probability is lower because you're at the back of the queue.

**Proposed: Lower to 0.35-0.45, but add an adverse-selection adjustment that scales with fill_prob uncertainty.** Since you can't measure queue position from L2, compensate by:
- Reducing `base_order_qty` when fill_prob is 0.35-0.50 (size proportional to confidence).
- Using the `queue_cancel_credit = 0.50` parameter more aggressively—this already attempts to account for queue dynamics, so lowering the fill-prob threshold is consistent with the model's own uncertainty acknowledgment.

**Overfitting risk:** Lowering fill_prob without queue data means more trades where you're at the back of the queue and get adversely selected. Monitor the realized adverse selection rate on entries with fill_prob 0.35-0.50 separately before scaling.

---

## 7. Changes Most Likely to Increase Trade Frequency Without Destroying Edge

**Rank-ordered by expected impact vs. risk:**

1. **Open BALANCED to conditional trading** (§3). This alone would open 35-57% of currently blocked observations. The score threshold and passive-only restriction protect against garbage entries. This is the single highest-impact change.

2. **Eliminate the redundant setup gate, rely on score thresholds.** This removes the contradictory absorption-blocking bug and the 4-way conjunction that currently limits entries to continuation-only (which is <5% of observations). Risk: slightly more noise entries at the margin. Mitigate with minimum score of 0.6-0.8.

3. **Fix aggressive_entry_score to 1.5** (from 2.0, which is unreachable). Currently, aggressive is dead code. Setting it to 1.5 makes aggressive reachable for the strongest signals. This matters for fast-moving markets where passive fill is unlikely but the directional signal is very strong. Risk: taker fees. Only enable on venues where the fee-tick ratio supports it (Binance: taker 4 bps on $0.01 tick = 100 ticks—still insane, so aggressive should remain off for Binance; HL HIP-3: taker 0.86 bps on wider ticks—might work).

4. **Lower min_fill_prob_passive to 0.40.** See §6.

5. **Make max_spread_ticks venue-class specific.** This opens CL and BRENTOIL for at least evaluation. Whether they have edge after costs is an empirical question you can't answer while they're blocked.

---

## 8. Symbol / Venue Class Recommendations

| Symbol | Action | Reasoning |
|--------|--------|-----------|
| **Binance ETHUSDC** | **KEEP** | Only venue with positive net edge (+0.048@1s, +3.200@2s). Maker fee = 0. Fix the 44.7% STALE issue (likely infrastructure, not parameter). The +3.200@2s suggests the strategy works when it can enter—the problem is entry frequency, not edge quality. |
| **HL ETH** | **WATCH** | Raw edge +0.313 exists but maker fee ≈ 3.6 ticks makes net -3.011. To be profitable, you need either: (a) raw edge ≥ 4 ticks (unlikely at 1s horizon), (b) maker rebate capture, or (c) much longer hold horizon. Only keep if hold horizon extends to 5-10s where raw edge might be larger. |
| **HL BTC** | **DROP** | Maker fee ≈ 10 ticks. Max possible expected_move from scoring = 5.1 ticks. The fee alone exceeds the best possible edge. This venue is structurally incompatible with the strategy's signal-to-fee ratio. No parameter tuning fixes this. |
| **HL CL** | **WATCH** | Raw edge +1.718 is the best of any symbol. Maker fee ≈ 0.2 ticks (HIP-3 rate). The net -0.876 is likely from spread cost (aggressive entries paying 3.5 ticks on 7-tick spread) + adverse selection. If you can enter passively on CL, the edge should be positive. Needs venue-class profile with max_spread_ticks ≥ 7. |
| **HL BRENTOIL** | **DROP** | 15-tick median spread, 88.9% ILLIQUID. Raw edge only +0.684. Even with HIP-3 fees, the spread cost alone kills any entry. Too thin for this strategy. |
| **HL HYPE** | **WATCH** | 0 entries—likely blocked by regime. HYPE is volatile and might have strong imbalance signals. Worth testing with opened BALANCED. |
| **HL SOL** | **WATCH** | Same as HYPE. |

---

## 9. Separate Profiles for Venue Classes?

**Yes. Three profiles are the minimum viable structure.**

| Profile | max_spread_ticks | stale_after_ms | maker_fee_bps | taker_fee_bps | aggressive_entry_score | passive_entry_score | min_fill_prob |
|---------|-------------------|-----------------|----------------|----------------|------------------------|---------------------|---------------|
| **Binance liquid majors** | 2 | 1000 | 0 | 4.0 | OFF (∞) | 1.0 | 0.45 |
| **HL liquid majors** | 2 | 1500 | 1.44 | 4.32 | OFF (∞) | 1.2 | 0.50 |
| **HL HIP-3** | 8 | 3000 | 0.29 | 0.86 | 1.5 | 1.0 | 0.40 |

Rationale:
- **Binance**: Maker 0 bps is the superpower. Passive entries are free. Aggressive is suicidal (100 ticks taker fee). Lower passive_entry_score because zero maker fee means even smaller edges are profitable. The aggressive path should be disabled entirely—no score threshold can overcome 100 ticks of taker cost.
- **HL majors**: 1.44 bps maker = 3.6+ ticks for ETH. Aggressive is also near-suicidal. Keep passive_entry_score higher. Consider whether this venue is viable at all (net edge is deeply negative currently).
- **HL HIP-3**: The low fee rate (0.29/0.86 bps) and wider spreads change the math entirely. Passive entries with low fee + wider adverse selection horizon could work. Aggressive might be viable on the strongest signals because taker fee in ticks is tiny. max_spread_ticks = 8 accommodates CL's 7-tick median spread while still blocking truly broken markets.

**Note on taker_fee_bps in your config:** The default `taker_fee_bps = 1.44` doesn't match any actual venue (Binance is 4.0, HL majors are 4.32, HL HIP-3 is 0.86). This is either overridden per-venue (not shown in default config) or a bug that's currently dormant because aggressive is unreachable. Verify this before enabling aggressive on any venue.

---

## 10. Prioritized Action Plan

### First 3 Architecture/Policy Changes

**P1. Eliminate BALANCED as hard NO_TRADE; replace with conditional directional states.**

Current: `return "BALANCED"` → hard-blocked.
Proposed:
```python
# In regime_classifier.classify(), replace final return:
score_l = self._quick_score_long(feat)  # lightweight directional score
score_s = self._quick_score_short(feat)

if score_l >= 0.6 and score_l > score_s:
    return "BALANCED_LONG"
if score_s >= 0.6 and score_s > score_l:
    return "BALANCED_SHORT"
return "NEUTRAL"  # still hard-blocked
```
In the decision logic: `BALANCED_LONG/SHORT` → passive-only, `passive_entry_score >= 0.8`, `base_order_qty` at 50% of continuation size.

**P2. Remove the setup gate (`long_setup`/`short_setup`). Use score-only entry filtering.**

Delete `long_setup()` and `short_setup()` from `SignalEngine`. In `choose_execution_mode()`, accept any non-blocked regime and use score thresholds directly:
```python
# Replace setup gate with score thresholds
if side == "BUY" and score_long >= self.cfg.passive_entry_score:
    # proceed to passive/aggressive selection
```
This fixes the absorption-blocking bug and the redundant double-filter. The score already encodes the same information with proportional weighting.

**P3. Fix the aggressive_entry_score unreachable bug and make it venue-profile-aware.**

Change `aggressive_entry_score` from 2.0 (unreachable, max score ~1.7) to 1.5. But only enable aggressive on venue profiles where taker fee in ticks is < expected_move. On Binance, set aggressive_entry_score = ∞ (disabled). On HL HIP-3, set to 1.5.

### First 3 Tuning Changes

**T1. Lower `min_fill_prob_passive` to 0.40-0.45.**
The current 0.60 threshold is appropriate for MBO-based queue estimation, not MBP/L2. With L2-only data, your fill probability estimate has high variance, and 0.60 filters out too many valid entries where the true fill probability is adequate but the estimate is noisy.

**T2. Make `max_spread_ticks` venue-class-specific (2 / 2 / 8 for the three profiles).**
This is technically a tuning change since it's a parameter, but the effect is architectural—it opens CL for evaluation.

**T3. Lower `passive_entry_score` to 1.0 for Binance profile.**
Given maker fee = 0 on Binance, even a score of 1.0 (expected_move = 3.0 ticks) yields positive passive edge after zero fee cost. The current 1.2 threshold is over-conservative for a zero-fee venue.

### What NOT to Change Yet

- **Do NOT change the TOXIC hard-block.** Spoof detection as a veto is appropriately defensive. Lowering the spoof threshold or allowing TOXIC regime entries would expose you to adversarial flow. Wait until you have MBO data and can validate spoof signals against actual cancellations.

- **Do NOT change the score weights (0.30/0.20/0.20/0.15/0.10) or feature scaling.** These are the core of your signal model. Changing them to increase trade count is textbook overfitting. Get more data with the architecture fixes first, then consider weight adjustments only with rigorous out-of-sample validation.

- **Do NOT add new features to the score.** The current 5-feature model + 2 penalty terms is at the right complexity level. Adding features to boost the max score above 1.7 (to make aggressive reachable) is the wrong fix—instead, lower the threshold.

- **Do NOT change `score_to_expected_move_ticks = 3.0`.** This is a critical calibration parameter. Changing it would alter the edge calculation for every entry and could mask whether the architecture changes are working. Keep it fixed until you have a clean comparison between old and new architecture on the same data.

---

## Summary: Where the System Is Over-Conservative vs. Appropriately Defensive

| Component | Verdict | Reasoning |
|-----------|---------|-----------|
| TOXIC hard-block | **Appropriately defensive** | Spoof is adversarial; blocking it is correct |
| STALE hard-block | **Appropriately defensive** | Trading on stale data is dangerous; but investigate the 44.7% rate on Binance |
| ILLIQUID hard-block | **Over-conservative** | max_spread_ticks=2 applied globally blocks HIP-3 by design |
| BALANCED hard-block | **Over-conservative** | The fallback state that catches 35-57% of observations should not be a hard wall |
| 4-condition setup conjunction | **Over-conservative AND redundant** | Same conditions as continuation regime; absorption is contradictory |
| min_fill_prob 0.60 | **Over-conservative** | Appropriate for MBO, too strict for MBP/L2 |
| aggressive_entry_score 2.0 | **Unreachable (bug)** | Max score ≈ 1.70; aggressive path is dead code |
| taker_fee_bps 1.44 default | **Potentially buggy** | Doesn't match any actual venue |