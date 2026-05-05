Based on your shadow run statistics and the provided Python logic, **your hypothesis is largely correct.** The system is over-constrained by rigid regime policies and Boolean `AND` gates that are suffocating a genuinely viable alpha (as seen in your Binance ETH expected net +3.2 ticks @ 2s).

Here is the exact structural review of your system:

### 1. Is this mainly architecture/policy, venue/profile design, or tuning?
This is primarily a **venue/profile design problem** mixed with an overly strict **architecture/policy problem**. 
It is *not* a simple tuning issue. You cannot "tune" your way out of applying a global `max_spread_ticks = 2.0` to Brent Oil (median spread 15 ticks) or out of a 4-condition Boolean `AND` gate that demands textbook perfection in every noisy market tick. 

### 2. Which parts should be reviewed as structural policy rather than tuned ad hoc?
*   **The Boolean Conjunctions (`long_setup` / `short_setup`):** Requiring 4 independent variables (Imbalance, Microprice, OFI, AVI) to simultaneously cross their thresholds is mathematically brutal in noisy MBP data. If each has a 20% independent probability of firing, the compound probability is 0.16%.
*   **The Hierarchy of Execution:** Regime currently overrides Expected Edge. If your `edge_passive_long` outputs a highly profitable expected value because the mathematical score is great, but the classifier conservatively labels it "BALANCED" because it missed one sub-condition, the system drops the trade. Edge should dictate the trade, not a bucket-based regime label.

### 3. Should BALANCED remain a hard NO_TRADE state? If not, what should replace it?
**No, it absolutely should not.** In your system, `BALANCED` is a catch-all for "healthy market that does not look like an explosive, textbook continuation/absorption." By blocking it, you are throwing away ~50% of your valid trading time on Hyperliquid.
*   **What to replace it with:** Remove `BALANCED` from the hard-block list. Instead, apply an **Edge/Score Penalty Regime Multiplier**. If Regime == BALANCED, require a higher hurdle rate (e.g., `passive_entry_score = 1.5` instead of `1.2` or require projected `edge > 1 tick` instead of `> 0`). Let the math of the execution mode selection decide if the trade is worth it.

### 4. Should max_spread_ticks and stale_after_ms be global, venue-class specific, or symbol specific?
*   `max_spread_ticks` MUST be **symbol-specific** (or at least dynamic via a rolling median). A 2-tick spread on crypto is normal; a 7-to-15 tick spread on Crude/Brent is normal. Applying 2 ticks blindly causes the 75-88% `ILLIQUID` block rate you are seeing.
*   `stale_after_ms` should be **venue-class specific**. Binance WebSocket updates are insanely fast; Hyperliquid update ticks on traditional fiat/commodity synthetics might naturally pause longer than 2 seconds without actually being "stale".

### 5. Is the current 4-condition setup gate too strict?
**Yes.** Microstructure features peak at different times. Microprice might skew *before* order flow imbalance (OFI) surges, and passive imbalance might deplete *while* aggressive volume (AVI) hits. 
*   **Alternative (M-of-N + Score):** Replace the hard `AND` gates with a flow-priority gate. 
    ```python
    def long_setup(self, feat: FeatureSnapshot) -> bool:
        # Require flow confirmation AND a strong overall score, 
        # let the continuous scoring engine handle the weighting of the rest.
        has_flow = (feat.ofi_500ms or 0.0) > 0.0 or (feat.avi_500ms or 0.0) > self.cfg.avi_trigger
        return has_flow and (feat.score_long or 0.0) >= self.cfg.passive_entry_score
    ```

### 6. Is min_fill_prob_passive=0.60 too strict given MBP / L2 data?
**Yes.** Because you do not have MBO (Match-By-Order) data, you cannot know your exact queue position. Typical MBP queue simulations assume you are at the absolute back of the line (pessimistic). Asking a pessimistic queue simulation for a 60% fill probability before the expected move occurs is severely over-defensive and will restrict you only to late-stage momentum entries (where you might suffer adverse selection).
*   **Recommendation:** Reduce to `0.40` or `0.45` to let the shadow run demonstrate if the passive orders would actually get filled and survive the markout.

### 7. Which changes would most likely increase trade frequency without obviously destroying edge?
1.  **Unblocking BALANCED:** Letting the `edge_passive` formula and `score >= 1.2` be the ultimate gatekeepers rather than the categorical label.
2.  **Relaxing `long_setup`:** Relying on the continuous `score_long` calculation (which already gracefully penalizes missing features via `0.0` additions) rather than the 4-lock Boolean gate.
3.  **Adjusting Spread Tolerance:** Changing Hyperliquid CL/Brent max spread to 10 and 20 ticks respectively. CL actually shows a massive raw edge of +1.718 at 1s! It is purely being blocked by the `max_spread_ticks=2` rule.

### 8. Which symbols / venue classes would you keep, watch, drop?
*   **Keep: Binance ETHUSDC.** (66 entries, positive expected net +3.200 @ 2s). You have real, verified alpha here. 0 bps maker fees make passive microstructure strategies highly viable.
*   **Watch: Hyperliquid xyz:CL.** Raw edge is +1.718 @ 1s, meaning your directional alpha is right, but the spread cost/fee is eating it or the execution is blocked. Fix the spread gate and observe.
*   **Watch: Hyperliquid ETH / BTC.** Negative expected edge right now, but this is likely because the 4-gate constraint is forcing the bot to enter *too late* (chasing exhaust flow). 
*   **Drop: Hyperliquid xyz:BRENTOIL.** Median spread of 15 ticks, heavily negative raw edge, terrible liquidity. Order-book microstructure alpha decays heavily in thinly traded proxy synthetics.

### 9. If you were redesigning this, would you create separate profiles?
Absolutely. Treating these three as the same is the core architecture flaw.
*   **Binance Liquid Majors:** Low latency, 0 bps maker fee. Profile: Prioritize passive execution, tight 2-tick spread limits, fast stale timeouts (1000ms), rely heavily on OFI.
*   **Hyperliquid Liquid Majors:** 1.44 bps maker fee. Profile: Passive execution is significantly more expensive. Requires a higher `score_to_expected_move_ticks` conversion to justify the fee.
*   **Hyperliquid HIP-3 / Wide-spreads (CL/Oil):** Profile: Spreads 5-15 ticks. Microprice skew and Imbalance dominate here, OFI is noisier. `max_spread_ticks` must be dynamic (`median_spread * 1.5`).

### 10. Prioritized Action Plan

**First 3 Architecture/Policy Changes:**
1.  **Remove BALANCED as a hard block:** In `decide()`, remove "BALANCED" from the regime block list. Add logic: `if feat.regime == "BALANCED": self.cfg.passive_entry_score += 0.3`.
2.  **Refactor `long_setup` / `short_setup`:** Delete the 4 `AND` statements. Replace with `(OFI > 0 OR AVI > trigger) AND score > threshold`. Let the continuous score do its job.
3.  **Dynamic Spread Gates:** Modify `RegimeClassifier` so `ILLIQUID` uses a symbol-specific config parameter for `max_spread_ticks`, rather than relying on the `global` 2.0 ticks.

**First 3 Tuning Changes:**
1.  Change `max_spread_ticks` for `xyz:CL` to `10.0` and `xyz:BRENTOIL` to `20.0` in their respective configuration injections.
2.  Lower `min_fill_prob_passive` to `0.45` across all profiles.
3.  Increase `stale_after_ms` for Hyperliquid traditional markets (CL/Oil) to `5000` assuming slower native update frequencies.

**What NOT to change yet:**
*   **Do NOT touch the feature formulas** (OFI, AVI, Imbalance, Microprice calculations). Your Binance ETH shadow run proves the core math predicts price direction beautifully (+3.2 ticks).
*   **Do NOT disable the `TOXIC`, `STALE`, or `ILLIQUID` regimes.** They protect you from spoofing and broken feeds, which are necessary defenses. We are just adjusting the *thresholds* that trigger them.
*   **Do NOT increase your position sizing or attempt live execution yet.** Run the shadow pipeline again with the relaxed gates and confirm that the expanded trade frequency does not bring the median edge below zero due to adverse selection.