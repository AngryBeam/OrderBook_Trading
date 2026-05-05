1. **This is mainly an architecture/policy problem.**
   The smoking gun is that a single global constant (`max_spread_ticks = 2.0`) blocks 75–89% of two Hyperliquid symbols whose median spreads are 7 and 15 ticks, while the same constant is applied to ETH with a 1-tick spread. That is not a tuning error; it is a category-mismatch in the policy layer. Per-symbol tuning cannot fix the structural contradiction of using one regime map, one fee schedule, and one execution gate across instruments with radically different microstructures.

2. **Review these as structural policy, not ad-hoc tuning:**
   - The regime classifier’s hard-block list (especially `BALANCED` and the uniform `ILLIQUID` definition).
   - The split between the `score_long/short` engine and the separate `long_setup/short_setup` 4-condition conjunction. The architecture computes a nuanced score and then ignores it in favor of a hard boolean gate.
   - Global fee defaults (`maker_fee_bps = 1.44`) when your actual fees vary from 0 to 1.44 bps across venues. This corrupts every edge calculation.
   - Absolute thresholds on `fill_prob` and `score` that do not account for estimator quality (MBP/L2 vs MBO).

3. **No. BALANCED should not remain a hard NO_TRADE state.**
   On a short-horizon order-book strategy, `BALANCED` is the resting state of a liquid market. Hard-blocking it means you only trade during discontinuous jumps, which is exactly when adverse selection is highest. Your Hyperliquid ETH data confirms this: the rare times the current strict filters let trades through produced negative expected net (-3.0 ticks @1s), suggesting you are catching the tail end of moves because you only unlock during extremes.
   **Replace it with:** a graded-risk state. Apply a position-size multiplier (e.g., 0.5×) or require a slightly higher confirmation score (e.g., `score >= 1.4` instead of `1.2`), but do not hard-block. Reserve hard blocks for `TOXIC`, `STALE`, and genuinely `ILLIQUID` instruments.

4. **`max_spread_ticks` and `stale_after_ms` should be symbol-specific at minimum.**
   Venue-class specific is an acceptable intermediate step, but insufficient: `xyz:CL` and `xyz:BRENTOIL` share a venue with ETH yet have 7× and 15× the spread. The correct architecture is to derive `max_spread_ticks` from the instrument’s own recent spread distribution (e.g., 75th percentile + N ticks) or to maintain a symbol-metadata table. `stale_after_ms` should also be feed-aware; your 44.7% `STALE` rate on Binance ETHUSDC vs near-zero elsewhere suggests the threshold is miscalibrated for that venue’s timestamping, not that the market is stale.

5. **Yes, the 4-condition setup gate is too strict and structurally inconsistent.**
   Your `score_long` already computes a weighted contribution from imbalance, microprice, OFI, AVI, and ETD. Requiring *all four* base features to simultaneously exceed hard thresholds ignores the substitutability of signals (e.g., strong OFI can compensate for moderate AVI). Worse, it creates a late-entry bias: by the time all four flags align, the micro-price dislocation has often already occurred.
   **Alternative:** Delete `long_setup` and `short_setup` entirely. Use the score engine you already built as the sole entry gate. Set a unified threshold (e.g., `score_long >= 1.0` for passive consideration, `>= 1.6` for aggressive). This is both simpler and more robust because it respects partial evidence rather than demanding consensus.

6. **Yes, `min_fill_prob_passive = 0.60` is too strict for MBP/L2.**
   With aggregated L2 you cannot see queue position, individual cancellations, or Level 3 order history. Fill probability is an extrapolation, not a measurement. A hard gate at 0.60 treats a noisy estimate as ground truth and will reject valid passive opportunities where you have edge but imperfect queue visibility.
   **Policy fix:** Lower to **0.30–0.40** for MBP/L2 profiles, or better, remove the hard gate and let the `edge_passive_*` functions do their job. If `edge_passive` is positive, the fill probability is already priced in. Using both an edge formula *and* an absolute fill-prob gate is double-counting risk.

7. **Changes most likely to increase frequency without obviously destroying edge:**
   - **Unblock `BALANCED`:** Allow trading in `BALANCED` with reduced size or a modestly elevated score threshold. This is the single largest frequency unlock (35–57% of time on majors).
   - **Unify entry on score:** Replace the 4-condition conjunction with `score >= 1.0` (passive) / `>= 1.5` (aggressive). Your scoring weights (0.30/0.20/0.20/0.15/0.10) are reasonable; use them.
   - **Symbol-profile spread limits:** Stop labeling wide-spread commodities as `ILLIQUID` by default; either profile them separately or pause them.
   - **Lower passive fill-prob gate to ~0.35.**
   - **Fix fee defaults:** Use venue-accurate fees so Binance passive edge is evaluated at 0 bps maker, not 1.44 bps. This alone may unlock valid passive entries on ETHUSDC.

8. **Keep / watch / drop:**
   - **Keep:** Binance ETHUSDC. It is the only symbol with positive expected net edge. However, fix the 44.7% `STALE` rate and the misapplied maker fee before sizing up.
   - **Watch:** Hyperliquid ETH. It has enough entries (249) to evaluate, but the expected net is negative. Do not trade it live until the policy changes are shadow-tested; the negative edge may be caused by the current over-strict gating selecting only toxic/lag entries.
   - **Watch (frozen):** Hyperliquid BTC, HYPE, SOL. Zero entries under current logic. After unblocking `BALANCED` and lowering score thresholds, run a new shadow generation to see if latent signal exists.
   - **Drop / freeze:** Hyperliquid `xyz:CL` and `xyz:BRENTOIL`. The expected net is negative, median spreads are 7–15 ticks, and your architecture is built for short-horizon micro-price extraction, not wide-spread carry or swing capture. These need a different strategy class, not tuning.

9. **Yes. You should create separate profiles.**
   The evidence demands at least three:
   - **Profile A: Binance liquid majors** (tight spread, 0 bps maker, high data velocity, lower latency tolerance).
   - **Profile B: Hyperliquid liquid majors** (tight spread, 1.44/4.32 bps fees, different spoof/absorption characteristics).
   - **Profile C: Hyperliquid wide-spread commodities** (wide spread, 0.29/0.86 bps fees, slow book, requires different regime logic—likely spread-capture rather than micro-price momentum).
   One-size-fits-all is why your system is blocking 90% of observations on some symbols while producing negative edge on others.

10. **Prioritized action plan:**

    **First 3 architecture/policy changes:**
    1. **Replace hard regime blocks with a regime-risk multiplier matrix.** `BALANCED` → 0.5× size/0.8× score threshold; `CONTINUATION` → 1.0×; `TOXIC`/`STALE`/`ILLIQUID` → 0×. This immediately unlocks the largest time bucket without removing defensive controls.
    2. **Delete the `long_setup`/`short_setup` 4-condition conjunction.** Route entry purely through `score_long`/`score_short` with thresholds `passive_entry_score = 1.0` and `aggressive_entry_score = 1.5`. This removes the structural contradiction in your decision graph.
    3. **Implement profile-based parameter routing.** Separate Binance majors, Hyperliquid majors, and Hyperliquid wide-spread commodities. Move `max_spread_ticks`, `stale_after_ms`, and fee schedules into the profile, not the global config. Freeze Profile C until redesigned.

    **First 3 tuning changes:**
    1. **Lower `min_fill_prob_passive` to 0.35** for all MBP/L2 profiles, or remove the hard gate and rely solely on `edge_passive`.
    2. **Set venue-accurate fees in each profile:** Binance maker 0 bps; Hyperliquid commodities maker 0.29 bps. Recalculate historical edge with correct costs.
    3. **Raise `spoof_toxic_threshold` slightly on Hyperliquid majors** or relax the `TOXIC` boundary. Your current `TOXIC` rate is 16.5%; if spoof detection is conservative, you may be rejecting tradeable flow. Test a 10–15% frequency increase in shadow mode.

    **What NOT to change yet:**
    1. **Do not add MBO or queue-depth models.** You are blocking 70–90% of decisions with policy; adding precision to a blocked system is low ROI and introduces overfitting risk.
    2. **Do not expand the feature set.** You recently reduced to 10–12 features. Keep it lean until the new gating architecture is validated.
    3. **Do not remove kill switches, order pacing, or hard stop logic.** Your risk architecture is appropriately defensive. The problem is selection bias, not risk management.

**Overfitting risk note:** Your current negative edge on Hyperliquid ETH likely stems from *selection bias*, not bad features. By hard-blocking `BALANCED` and requiring 4 simultaneous signals, you are filtering for the most extreme—and therefore most adversely selected—moments. If you open the gates, you must resist the urge to immediately re-tune thresholds to "chase" positive shadow results. Run at reduced size for at least one full shadow generation before scaling, or you will overfit the new policy to sparse historical data.