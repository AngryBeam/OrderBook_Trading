# Technical Architecture Review: Order-Book Trading Decision System

## 1. Primary Classification: **Architecture/Policy Problem**

Your hypothesis is largely correct. The data reveals a structural bottleneck, not a tuning problem. The evidence is clear:

- Hyperliquid BTC: **53.1% in BALANCED**, yet entry_count = 0
- Hyperliquid ETH: **57.4% in BALANCED**, yet edge is **-3.011 @1s** (negative)
- Binance ETHUSDC: **35.2% in BALANCED**, and this is where you actually have positive edge (+0.048)
- xyz:CL and xyz:BRENTOIL: ILLIQUID at 75.9% and 88.9% respectively — these are venue/instrument mismatches, not threshold problems

The decision pipeline is rejecting the majority of opportunities before the scoring and edge logic even executes. This is a policy architecture issue, not a calibration issue.

---

## 2. Structural Policy vs Ad Hoc Tuning

The following should **never be tuned ad hoc** — they are policy decisions that shape the entire strategy:

**a) Regime classifier hierarchy and hard-block rules**
This is the first gate in the pipeline. Every decision to hard-block a regime is a policy statement about market conditions under which the strategy should not operate. These should be reviewed as policy, not as parameters to tweak.

**b) Setup gate structure (AND vs weighted vs single-trigger)**
The current 4-condition AND gate is a structural choice. Changing `imbalance_trigger` from 0.12 to 0.10 is tuning; replacing the AND with a 3-of-4 scoring gate is a structural redesign. Do not mix these.

**c) Execution mode selection logic**
The relationship between passive and aggressive modes — and the conditions under which each is chosen — is a policy design, not a parameter. The current logic that requires `passive_edge >= aggressive_edge` before considering passive is overly conservative given the fee structures you're operating in.

**d) Fee-aware edge normalization**
Your fee structure varies dramatically: Binance maker = 0 bps vs xyz:BRENTOIL maker = 0.29 bps vs taker = 0.86 bps. The edge calculations must account for this per-venue, and this is a policy-level requirement, not a per-symbol tuning task.

---

## 3. BALANCED as Hard NO_TRADE: **Should Be Replaced**

**Direct answer: No, BALANCED should not remain a hard NO_TRADE.**

The evidence is damning: you're hard-blocking the most common regime on every venue, and the only venue with positive edge (Binance ETHUSDC) still suffers from this. The BALANCED state means "no clear directional pressure" — it does not mean "adverse conditions."

**What should replace it:**

Replace the hard block with a **conditional permit** structure. A possible implementation:

```python
def can_trade_in_balanced(feat, cfg):
    # In BALANCED, require elevated confidence or accept higher costs
    if feat.spread_ticks <= 1.0:  # tight spread only
        if feat.fill_prob_bid1_2s >= 0.70 or feat.fill_prob_ask1_2s >= 0.70:  # relaxed fill requirement
            if feat.etd_bid_1_3_ms <= cfg.max_entry_eta_ms and feat.etd_ask_1_3_ms <= cfg.max_entry_eta_ms:
                return True
    return False
```

Alternatively, make BALANCED a **reduced-score regime** rather than a block. In BALANCED, apply a score multiplier of 0.7x but still allow execution if the unblocked score exceeds thresholds.

**Do not** change BALANCED handling until you have shadow-run data confirming that the conditional permit does not increase adverse selection. The current negative edge on Hyperliquid ETH suggests that some of your trades in the current non-BALANCED regime are already problematic — confirm that adding BALANCED opportunities does not make this worse before full deployment.

---

## 4. max_spread_ticks and stale_after_ms: **Venue-Class Specific with Symbol Override Capability**

**Your current error: treating these as global.**

The data is clear:
- Liquid majors (BTC, ETH on both exchanges): median spread = 1 tick, these work fine at max_spread = 2.0
- xyz:CL: median spread = 7 ticks — you're blocking 75.9% as ILLIQUID at spread > 2.0
- xyz:BRENTOIL: median spread = 15 ticks — you're blocking 88.9% as ILLIQUID

**Recommended structure:**

```python
class VenueProfile:
    liquid_major_spread_ticks: float = 2.0
    wide_spread_spread_ticks: float = 8.0
    liquid_major_stale_ms: float = 2000
    illiquid_stale_ms: float = 3000  # wider venues need more patience
```

- **Binance ETHUSDC / Hyperliquid BTC / ETH / HYPE / SOL**: Venue class = liquid_major
- **Hyperliquid xyz:CL**: Venue class = wide_spread (or drop — see section 8)
- **Hyperliquid xyz:BRENTOIL**: Venue class = wide_spread (or drop — see section 8)

This is architecture, not tuning. You need the profile system to exist before per-symbol tuning can be meaningful.

---

## 5. 4-Condition Setup Gate: **Too Strict, Replace with Weighted Scoring**

The AND gate requires all four to fire simultaneously: imbalance > 0.12, microprice_skew > 0.08, OFI_500ms > 0, AVI_500ms > 0.10. With these thresholds, the joint probability is extremely low in most market conditions.

**The concrete problem:** OFI and AVI are measuring related but noisy phenomena. Asking for both to agree strictly, AND asking for microprice_skew to also agree, AND asking for raw imbalance to exceed 0.12 is setting up for almost zero trades in anything but the most obvious momentum.

**Simpler and more robust alternative — use a 3-of-4 scoring gate:**

```python
def setup_score(feat, cfg) -> tuple[float, str]:
    conditions = 0
    contributions = []

    imbalance_pass = abs(feat.imbalance_5 or 0) > cfg.imbalance_trigger
    if imbalance_pass:
        conditions += 1
        contributions.append(0.30)

    skew_pass = abs(feat.microprice_skew_ticks or 0) > cfg.microprice_skew_trigger_ticks
    if skew_pass:
        conditions += 1
        contributions.append(0.25)

    ofi_pass = (feat.ofi_500ms or 0) > 0 if side == "LONG" else (feat.ofi_500ms or 0) < 0
    if ofi_pass:
        conditions += 1
        contributions.append(0.20)

    avi_pass = (feat.avi_500ms or 0) > cfg.avi_trigger if side == "LONG" else (feat.avi_500ms or 0) < -cfg.avi_trigger
    if avi_pass:
        conditions += 1
        contributions.append(0.25)

    if conditions >= 3:  # 3-of-4 passes
        return sum(contributions), "SETUP_OK"
    else:
        return 0.0, "NO_SETUP"
```

**Why this is more robust:**
- Reduces sensitivity to any single feature being noisy
- Maintains directional confidence (still requires imbalance and skew to agree on direction)
- Increases trade frequency without lowering the quality bar dramatically

**Overfitting warning:** The weights (0.30, 0.25, 0.20, 0.25) are currently arbitrary. Do not tune these with your current dataset size. Use theory-based defaults and let shadow runs generate data before you consider tuning weights. The current setup with AND logic is actually safer from an overfitting perspective because it's harder to overfit to a conjunctive filter — but it's too strict, not overfit.

---

## 6. min_fill_prob_passive = 0.60: **Too Strict Given MBP Data**

**Direct answer: Yes, it is too strict.**

Your own prior decision noted: "Fill Probability/ETA จาก MBP/L2 โดยไม่มี MBO Data ยังเป็น Estimation ที่อาจคลาดเคลื่อน" — and this is correct.

With MBP (not MBO), your fill probability estimate is derived from:
- Queue position estimation (inferred, not known)
- Historical fill rates on similar spread conditions
- ETD from L2 depth (approximation)

None of these give you true fill probability. A value of 0.60 implies high confidence that your passive order will be filled without needing to chase. With MBP-based estimation, your actual fill rate may vary substantially from this estimate.

**Recommendation:** Drop to 0.40 for MBP-based estimation, and add an ETA-based fallback:

```python
def passive_permitted(feat, cfg):
    fill_ok = (feat.fill_prob_bid1_2s or 0) >= cfg.min_fill_prob_passive
    eta_ok = (feat.etd_bid_1_3_ms or float('inf')) <= cfg.max_entry_eta_ms
    return fill_ok or eta_ok  # allow if either condition is met
```

This gives you a fallback when fill_prob estimation is uncertain but the book depth suggests reasonable execution speed.

**Overfitting risk:** Be aware that adjusting fill_prob thresholds based on observed trade outcomes can lead to in-sample overfitting. Your shadow runs generate decisions but not real fills — you don't have true fill rate data yet. This threshold should be validated against historical MBO data if available, not against your shadow run.

---

## 7. Changes to Increase Trade Frequency Without Destroying Edge

**High-impact, low-risk changes in priority order:**

**a) Replace BALANCED hard-block with conditional permit**
This alone would unlock 35-57% of blocked opportunities on each venue. This is the single highest-impact change available.

**b) Replace 4-condition AND gate with 3-of-4 scoring gate**
Moderate impact — increases setup frequency without dramatically lowering directional confidence.

**c) Relax fill_prob threshold to 0.40 with ETA fallback**
Moderate impact on passive execution frequency — currently the second-hardest gate after regime.

**d) Add spread-tier in execution mode selection**
Current logic does not differentiate execution cost by spread. At 1-tick spread, passive has clear edge over aggressive. At 7-tick spread (xyz:CL), the calculus reverses — aggressive with tighter timing may be preferable. Add:

```python
if feat.spread_ticks <= 1.5:
    # Prefer passive
    require pass_edge >= 0 and pass_edge >= agg_edge * 0.8
elif feat.spread_ticks >= 5.0:
    # Prefer aggressive or skip
    require agg_edge > 0 and score >= 1.5
```

**e) Do NOT lower entry score thresholds yet**
Aggressive_entry_score = 2.0 and passive_entry_score = 1.2 are theoretically grounded in your edge model. Reducing these without understanding why you're not reaching them is dangerous. The real problem is the upstream gates blocking opportunities, not the downstream scoring thresholds.

---

## 8. Symbol/Venue Retention: Keep / Watch / Drop

**Keep:**
- **Binance ETHUSDC**: Positive edge (+0.048 @1s), reasonable regime distribution, median spread 1 tick. This is your best profile right now. Focus on reducing STALE rate (44.7%) — likely a data feed issue, not a strategy issue.

**Watch:**
- **Hyperliquid BTC**: No trades yet (entry_count = 0), but 53.1% BALANCED is a policy problem, not a market problem. The BTC market is liquid. If you fix BALANCED handling, you should get data here. Monitor for at least 100 entries before drawing conclusions.
- **Hyperliquid ETH**: Negative edge (-3.011 @1s) but 249 entries — this is concerning but may be recoverable if you fix: (1) BALANCED handling, (2) fee-aware edge normalization (maker 1.44 bps vs taker 4.32 bps means passive execution is critical here), (3) consider whether your fill_prob model is systematically wrong for this venue.

**Drop (or complete profile redesign):**
- **Hyperliquid xyz:CL**: ILLIQUID 75.9%, median spread 7 ticks, negative edge (-0.876 @1s). This is not a liquid major. Your current profile is designed for 1-tick spread instruments. Drop this or redesign the profile entirely with: max_spread_ticks = 10, stale_after_ms = 3000, maker_fee_normalized = 0.29 bps, and different setup conditions (the 4-condition AND is clearly wrong for this spread profile).
- **Hyperliquid xyz:BRENTOIL**: ILLIQUID 88.9%, median spread 15 ticks, negative edge (-1.988 @1s). This instrument is not suitable for your current strategy design. The wide spread means your edge per trade needs to be > 15 ticks just to cover half-spread + fees. Drop this unless you invest in a dedicated wide-spread profile.

**No data yet (do not act):**
- Hyperliquid HYPE, SOL: entry_count = 0. These need at least 100 shadow entries before you can evaluate. They may be waiting for BALANCED to be fixed.

---

## 9. Profile Redesign: Separate Profiles Required

**Yes, you need at least 3 distinct profiles:**

**Profile 1: Binance Liquid Majors**
- Fee: maker 0 bps, taker 4 bps (passive-first imperative is lower — maker rebate exists)
- Spread: max 2 ticks
- Staleness: 2000 ms
- Regime handling: fix BALANCED, watch STALE rate (data feed quality)

**Profile 2: Hyperliquid Liquid Majors (BTC, ETH, SOL, HYPE)**
- Fee: maker 1.44 bps, taker 4.32 bps (passive-first imperative is higher — maker rebate offset vs taker cost)
- Spread: max 2 ticks
- Staleness: 2000 ms
- Regime handling: fix BALANCED as priority, TOXIC at 16-17% may need review (threshold may need lowering)

**Profile 3: Hyperliquid HIP-3 / Wide-Spread Instruments (xyz:CL, xyz:BRENTOIL)**
- Fee: maker 0.29 bps, taker 0.86 bps (very different fee structure — per-trade cost is lower, but spread cost dominates)
- Spread: max 10-15 ticks (current 2-tick limit blocks 75-90% of data)
- Staleness: 3000 ms (slower book, longer ETA)
- Setup conditions: fundamentally different — imbalance_trigger may need to be 0.20+ to filter noise at wide spread, microprice_skew_trigger_ticks should scale with tick value, AVI_trigger needs recalibration
- Edge model: recalibrate expected_move_ticks and adverse_cost_ticks for wider spreads

---

## 10. Prioritized Action Plan

### First 3 Architecture/Policy Changes

**1. Restructure Regime Classifier: Remove BALANCED Hard Block (P0)**

Implement conditional permit logic for BALANCED. This is the single highest-impact architectural change. Target: reduce NO_TRADE from regime gate by 35-57% on Hyperliquid venues.

Current logic:
```python
if regime in {TOXIC, BALANCED, ILLIQUID, STALE}: NO_TRADE
```

Replace with:
```python
blocked = {TOXIC, ILLIQUID, STALE}  # BALANCED removed
if regime in blocked: NO_TRADE
elif regime == "BALANCED":
    if can_trade_in_balanced(feat, cfg): continue_to_setup
    else: NO_TRADE
```

**2. Replace Setup Gate: AND → Weighted 3-of-4 (P1)**

Implement the scoring gate described in section 5. This changes the setup from a conjunctive filter to a weighted pass, increasing frequency while maintaining directional confidence.

**3. Implement Venue-Class Profile System (P1)**

Build the profile hierarchy (liquid major vs wide-spread) before doing any per-symbol tuning. Without this, you're tuning parameters that are fundamentally wrong for some instruments. This is infrastructure, not strategy — get this right before optimizing thresholds.

### First 3 Tuning Changes

**1. Relax fill_prob_passive to 0.40 with ETA fallback (P1)**

This directly addresses the MBP estimation uncertainty while preserving a quality floor.

**2. Add Spread-Tier Logic to Execution Mode Selection (P2)**

As described in section 7d. This changes how passive vs aggressive is chosen based on spread width, which is critical for wide-spread instruments and will improve edge capture on all venues.

**3. Normalize Edge Calculation by Venue Fee Structure (P2)**

Your current edge calculations may not be properly accounting for the fee differential between maker and taker on Hyperliquid. Recalibrate passive_edge and aggressive_edge calculations to include per-venue fee normalization. This affects both entry decisions and P&L expectations.

### What NOT to Change Yet

**1. Do not tune per-symbol thresholds (imbalance_trigger, avi_trigger, etc.) until profiles exist**
Your current architecture treats all symbols with the same thresholds. Tuning BTC imbalance_trigger without fixing the profile system will produce results that don't generalize.

**2. Do not lower entry score thresholds (passive_entry_score, aggressive_entry_score)**
These are grounded in your edge model. The problem is not that the thresholds are too high — it's that upstream gates are preventing opportunities from reaching them.

**3. Do not add ML-based regime classification without rigorous out-of-sample validation**
Your regime classifier has known weaknesses (per your own prior note: "Regime Detection ยังไม่มีวิธีที่ชัดเจน"). Adding ML complexity before fixing the structural issues will make debugging harder and overfitting risk higher.

---

## Summary

Your hypothesis is correct: **this is primarily an architecture/policy problem**, not a tuning problem. The BALANCED hard-block is the single most damaging policy decision in your system. The 4-condition AND gate is the second. Together, these two structural choices are blocking >70% of opportunities on Hyperliquid venues and >35% on Binance, while the instruments that do trade (ETH, xyz:CL) show negative edge suggesting the underlying edge model needs fee-aware recalibration, not threshold tuning.

**The fix sequence:** Fix BALANCED policy → Implement venue profiles → Replace AND gate → Relax fill_prob → Add spread-tier execution logic. Only then does per-symbol threshold tuning become meaningful.