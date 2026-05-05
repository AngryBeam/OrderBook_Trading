## 1. Is this mainly:
### **Mainly an architecture/policy problem**

But with a **strong secondary venue/profile design problem**.  
It is **not mainly a per-symbol tuning problem**.

Why I say that from your exact logic and results:

- **Binance ETHUSDC**
  - `STALE 44.7%` and `BALANCED 35.2%`
  - That means your largest blocker on the one symbol with **positive net expectancy** is not symbol tuning. It is:
    - data/feature liveness policy (`STALE`)
    - regime fallback policy (`BALANCED`)
- **Hyperliquid BTC / ETH**
  - Dominant blocker is `BALANCED`, not symbol-specific thresholds.
  - But on **Hyperliquid ETH** you already got `249` entries and **net negative** expectancy despite positive raw markout.
  - That says the issue there is **not “need more trades” first**. It is **profile/cost design**.
- **Hyperliquid xyz:CL / xyz:BRENTOIL**
  - `ILLIQUID` dominates because `max_spread_ticks = 2.0` while median spread is `7` and `15` ticks.
  - That is not a tuning miss. That is a **strategy-profile mismatch by construction**.

### Your hypothesis is directionally right, but incomplete
You are right that **hard-blocking `BALANCED`** is a major blocker.

But the bigger diagnosis is:

1. **Structural gating architecture is too restrictive**
   - `BALANCED` is a hard block
   - continuation classification reuses the same strict conjunction as setup
   - setup then rechecks the same conjunction
   - execution then adds another hard gate
2. **One execution branch is effectively dead**
   - With your current score construction, **`aggressive_entry_score = 2.0` is unreachable**
3. **Global profile defaults are being applied to incompatible venue/instrument classes**
   - especially `max_spread_ticks = 2.0`
4. **`STALE 44.7%` on Binance ETHUSDC is an architectural/data-health problem**
   - not a tuning problem
   - and not evidence that your strategy should simply loosen thresholds

---

## 2. Which parts should be reviewed as structural policy rather than tuned ad hoc?

These are **structural-policy issues**, not things I would tune per symbol first:

### A. Regime architecture
Right now the classifier is not really classifying the market broadly. It is mostly doing:

- `BUY_CONTINUATION` if strict full continuation pattern
- `SELL_CONTINUATION` if strict full continuation pattern
- `ABSORPTION` if strict absorption pattern
- otherwise `BALANCED`

Then `BALANCED` is hard-blocked.

That means **“not matching my strongest continuation template” = NO_TRADE**.  
That is not a neutral regime model; it is a **policy gate hidden inside the regime layer**.

### B. Duplication of the same directional gate in two layers
You require the same 4-condition conjunction:
- in the **regime classifier**
- again in `long_setup` / `short_setup`

So you are effectively doing:

1. continuation label gate
2. setup gate
3. score gate
4. execution gate

That is structural over-filtering.

### C. Aggressive mode is effectively disabled
From your code:

- max long score before penalties is:
  - imbalance: `0.30 * 2 = 0.60`
  - microprice: `0.20 * 2 = 0.40`
  - OFI: `0.20 * 1 = 0.20`
  - AVI: `0.15 * 2 = 0.30`
  - ETD edge: `0.10 * 2 = 0.20`

Total max = **`1.70` before penalties**

But:

- `aggressive_entry_score = 2.0`

So **aggressive can never fire** under the shown score model.

That is not tuning. That is a logic/design bug.

### D. `BALANCED` as a hard block
This is policy, not tuning.

In short-horizon MBP/L2 systems, a large share of time will look “balanced” unless you define continuation very loosely.  
Blocking it outright is a **design choice**, not a market fact.

### E. Global spread policy across incompatible markets
`max_spread_ticks = 2.0` is structural policy.

It is reasonable for:
- Binance ETHUSDC
- maybe Hyperliquid liquid majors

It is not reasonable for:
- instruments with median spread `7` or `15` ticks

That should be a **profile design decision**, not per-symbol tuning roulette.

### F. `STALE` semantics
`STALE` is a correct hard block **conceptually**.

But `STALE 44.7%` on a liquid Binance pair is not a “threshold tuning” issue. It says:

- feed freshness policy
- feature update cadence
- missing-spread handling
- snapshot/build timing

need architectural review.

### G. Score-to-edge mapping
This is also structural:

\[
expected\_move\_ticks = score \times 3.0
\]

Using one global mapping across:
- Binance ETHUSDC
- Hyperliquid ETH
- Hyperliquid BTC
- CL
- BRENTOIL

is not credible as a general edge model.

That should be **profile-level calibration**, not per-symbol threshold tweaking.

### H. Fee/cost treatment by profile
Especially important because your reported economics differ sharply:

- Binance ETHUSDC: maker `0`, taker `4 bps`
- Hyperliquid majors: maker `1.44 bps`, taker `4.32 bps`
- Hyperliquid CL/BRENTOIL: maker `0.29 bps`, taker `0.86 bps`

This changes passive/aggressive viability by venue class.  
That is **profile design**, not per-symbol tuning.

---

## 3. Should `BALANCED` remain a hard `NO_TRADE` state? If not, what should replace it?

### No, `BALANCED` should not remain a hard `NO_TRADE` state.

It should become a **soft regime label**, not a blocker.

Right now `BALANCED` means:

> “did not satisfy my strict continuation or absorption template”

That is not the same as:

> “there is no tradeable opportunity”

### What should replace it?
Use a two-layer distinction:

#### Hard-block states
Keep hard block only for:
- `STALE`
- `INVALID_BOOK` / missing spread / crossed book
- `ILLIQUID_PROFILE_BLOCK`
- `TOXIC_EXTREME`

#### Soft descriptive states
Use these as labels only:
- `BALANCED`
- `BUY_CONTINUATION`
- `SELL_CONTINUATION`
- `BUY_ABSORPTION`
- `SELL_ABSORPTION`

Then make policy depend on the state:

### Proposed replacement policy
#### If regime is `BALANCED`
Do **not** hard block. Instead:

- allow **passive-only** initially
- require stronger execution-quality conditions
- require score threshold above a profile-specific minimum
- require at least one real-flow confirmation

Example:

```python
if feat.regime == "BALANCED":
    allow_long = (
        (
            (feat.ofi_500ms or 0.0) > 0.0
            or (feat.avi_500ms or 0.0) > 0.05
        )
        and (feat.score_long or 0.0) >= 1.0
        and (feat.spread_ticks or 999) <= preferred_spread_ticks
        and passive_edge > 0.0
        and passive_edge >= aggressive_edge + 0.25
    )
    # passive only
```

I would start with:

- `BALANCED` = **passive-only**
- no aggressive entries from `BALANCED`
- continuation states can allow both passive and aggressive, subject to profile

That gives you more frequency **without immediately opening the floodgates**.

---

## 4. Should `max_spread_ticks` and `stale_after_ms` be:
### `max_spread_ticks`
### **Venue-class specific**, with optional symbol override

Not global.

Reasoning from your results:

- `2.0` works as a plausible upper bound for liquid majors
- it makes `xyz:CL` and `xyz:BRENTOIL` structurally non-tradeable

That is not a symbol-level tuning issue; it is saying these instruments belong to a different class.

If forced into one category:
- **`max_spread_ticks` = venue-class specific**

Recommended profile-level policy:
- **Binance liquid majors**: `1.5–2.0`
- **Hyperliquid liquid majors**: `1.0–2.0`
- **Hyperliquid wide-spread / HIP-3 / commodities**: not this strategy, or separate profile/strategy entirely

---

### `stale_after_ms`
### **Symbol specific**, ideally dynamic

If forced into your three choices, I would choose:
- **symbol specific**

Because stale should track:
- event cadence
- quote life
- symbol update frequency

A liquid Binance ETHUSDC book and a slow wide-spread instrument should not share one stale clock.

But more importantly:

> Do **not** solve `STALE 44.7%` by simply increasing `stale_after_ms`.

That would hide a pipeline problem.

For short-horizon trading, `2000ms` is already not tight.  
If ETHUSDC is still `STALE` 44.7% of the time, the problem is likely:

- feature snapshots not updating when they should
- spread missing propagation
- book rebuild gaps
- clocking issue
- state invalidation too broad

So:
- **`max_spread_ticks`: venue-class specific**
- **`stale_after_ms`: symbol specific / dynamic**
- but first **audit the stale path**

---

## 5. Is the current 4-condition setup gate too strict? If yes, what simpler or more robust alternative would you use?

### Yes, it is too strict.
Not only because of threshold values, but because of **where it sits in the stack**.

You currently require all of:

- `imbalance_5 > 0.12`
- `microprice_skew_ticks > 0.08`
- `OFI_500ms > 0`
- `AVI_500ms > 0.10`

Then you also require:
- non-blocked regime
- score threshold
- execution edge threshold

This is too strict structurally.

### Why it is over-conservative
Because you are requiring:
- **2 displayed-liquidity signals**
- **2 executed-flow signals**
- all same direction
- simultaneously
- before score/execution even matter

In MBP/L2 short horizon, these signals are correlated but not perfectly synchronized.  
Requiring all four throws away many real candidate states.

### More robust alternative
I would replace the 4-of-4 conjunction with:

## **1 flow + 1 book + score**
For long:

### Flow condition: require at least one
- `OFI_500ms > 0`
- or `AVI_500ms > 0.05`

### Book condition: require at least one
- `imbalance_5 > 0.08`
- or `microprice_skew_ticks > 0.03`

### Then require
- `score_long >= threshold_profile`
- no hard block
- execution edge positive

Example:

```python
def long_candidate(feat, cfg):
    flow_ok = ((feat.ofi_500ms or 0.0) > 0.0) or ((feat.avi_500ms or 0.0) > 0.05)
    book_ok = ((feat.imbalance_5 or 0.0) > 0.08) or ((feat.microprice_skew_ticks or 0.0) > 0.03)
    return flow_ok and book_ok
```

Then:
- `BUY_CONTINUATION` can lower the score requirement slightly
- `BALANCED` can raise it slightly and restrict to passive-only

This is much more robust than 4-of-4.

### Why this is safer than just lowering all thresholds
Because it preserves:
- one real-flow confirmation
- one book confirmation
- score as strength aggregator

That is better than blindly loosening every threshold.

---

## 6. Is `min_fill_prob_passive = 0.60` too strict given MBP/L2 instead of MBO?

### Yes, as a hard gate, it is too strict for MBP/L2.

Why:

- with MBP you do **not** observe real queue position
- you only estimate queue ahead
- cancellation credit is guessed
- hidden liquidity is invisible
- fill ETA / fill probability are noisier than under MBO

So a hard rule like:

\[
fill\_prob \ge 0.60
\]

is overly punitive when the estimator itself is uncertain.

### Also, you are double-gating fillability
You already require:
- `fill_prob >= 0.60`
- and `fill_eta < opposing ETD`

Those are related concepts.  
Using both as hard binary gates is over-conservative.

### My recommendation
For MBP/L2:
- keep fill probability in the **edge model**
- lower the hard floor, or remove it as a hard floor

Suggested starting ranges:

- **Binance liquid majors**: `0.40–0.50`
- **Hyperliquid liquid majors**: `0.35–0.45`
- **wide-spread instruments**: not worth tuning here yet

A better structure is:

```python
passive_allowed = (
    fill_eta < opposing_etd
    and passive_edge > 0
    and score >= threshold
)
```

Then use `fill_prob` inside `passive_edge`, not as a second hard veto.

### Important caveat
Do **not** interpret this as “loosen passive everywhere”.

On Hyperliquid ETH your net edge is already negative.  
So lowering `min_fill_prob_passive` there should only happen **after** profile redesign, not as a blind global tweak.

---

## 7. Which changes would most likely increase trade frequency without obviously destroying edge?

Ranked from best to worst trade-off:

### 1. Fix the `STALE` path on Binance ETHUSDC
This is the cleanest frequency gain because it is likely **false suppression**, not real risk control.

`STALE 44.7%` on a liquid Binance pair is not a sign that the market is unusable.  
It is a sign your pipeline is withholding evaluation too often.

This change should increase opportunity count **without loosening signal quality**.

---

### 2. Stop hard-blocking `BALANCED`
Replace with:
- soft label
- passive-only policy at first
- slightly higher score requirement than continuation

This should materially increase frequency on:
- Binance ETHUSDC
- Hyperliquid BTC
- Hyperliquid ETH

without immediately allowing the worst aggressive/cost-sensitive trades.

---

### 3. Replace 4-of-4 setup with `1 flow + 1 book + score`
This will increase candidate count in a controlled way.

It is a structural improvement, not a reckless threshold cut.

---

### 4. Make aggressive mode actually reachable
Right now it is effectively impossible.

But I would be selective:
- **Binance liquid major profile**: yes, make aggressive reachable
- **Hyperliquid liquid majors**: probably keep aggressive very limited or disabled until fee-adjusted evidence improves
- **wide-spread instruments**: no

---

### 5. Relax passive fill hard gate modestly
Lower:
- from `0.60`
- to something like `0.40–0.50` for liquid majors

This should help passive frequency, especially under MBP uncertainty.

---

### What would increase frequency but likely damage edge?
These are the wrong first moves:

- lowering `TOXIC` threshold globally
- increasing `stale_after_ms` to hide stale issues
- loosening spread limits on wide-spread instruments under the same strategy
- enabling aggressive more often on Hyperliquid ETH while net edge is already negative

---

## 8. Which symbols / venue classes would you:
### Keep
#### **Binance ETHUSDC**
Reason:
- median spread `1 tick`
- current net expectancy is the only clearly positive one in your table
- the current blocker is mostly structural (`STALE`, `BALANCED`), not lack of raw opportunity

This is the best candidate for policy redesign validation.

---

### Watch
#### **Hyperliquid BTC**
Reason:
- zero entries now, so you do not yet know whether frequency is being suppressed by policy only or by genuine lack of edge
- should be reevaluated after:
  - `BALANCED` softening
  - candidate gate redesign
  - profile-specific execution policy

#### **Hyperliquid ETH**
Reason:
- enough entries to show a real issue
- raw markout is positive but **net is negative**
- that strongly suggests **cost/profile mismatch**, not just low frequency

I would keep it in shadow, but mainly as a **passive-biased profile test**, not as a general strategy validation symbol.

#### **Hyperliquid SOL / HYPE**
Reason:
- zero entries
- likely affected by the same structural gating as BTC
- worth watching only after regime/profile redesign

---

### Drop
#### **Hyperliquid xyz:CL**
#### **Hyperliquid xyz:BRENTOIL**

From this strategy class, I would drop them now.

Why:
- median spreads `7` and `15` ticks
- currently structurally blocked by your own spread policy
- when they do pass, raw markout is positive but **net is still negative**
- this is exactly the type of market where MBP short-horizon continuation logic plus your current edge model is least reliable

These are not “needs tuning.”  
They are “belongs to a different strategy family or not worth trading here.”

---

## 9. If redesigning this, would I create separate profiles for:
### Yes — absolutely.

I would create at least these 3 profiles:

### A. Binance liquid majors
Examples:
- ETHUSDC-like

Characteristics:
- tight spread
- high update frequency
- maker cost favorable
- aggressive can be viable if signal strong

Policy:
- `BALANCED` soft, passive-first
- aggressive reachable
- tighter stale clock
- stricter spoof filter is okay

---

### B. Hyperliquid liquid majors
Examples:
- BTC / ETH / SOL / HYPE

Characteristics:
- still liquid, but economics differ
- maker fee is positive
- taker fee is materially punitive
- aggressive entries need much stronger evidence

Policy:
- passive-biased
- aggressive rare or disabled initially
- score-to-edge mapping calibrated separately
- higher skepticism of small raw markout because costs dominate

---

### C. Hyperliquid HIP-3 / wide-spread instruments
Examples:
- `xyz:CL`, `xyz:BRENTOIL`

Characteristics:
- spread regime is completely different
- fill/queue assumptions from liquid majors do not transfer
- same `max_spread_ticks` logic is meaningless here

Policy:
- separate profile at minimum
- realistically: separate strategy family

So yes:
- **Binance liquid majors**
- **Hyperliquid liquid majors**
- **Hyperliquid HIP-3 / wide-spread instruments**

should not share one policy surface.

---

## 10. Prioritized action plan

### First 3 architecture/policy changes

#### 1. Audit and fix the `STALE` path first
Especially for Binance ETHUSDC.

Why first:
- `STALE 44.7%` is too large on your best symbol
- fixing false stale suppression can increase frequency without degrading edge

What to review:
- why `spread is missing`
- whether feature snapshots are produced on every valid book/trade event
- whether stale flags persist too long
- whether snapshot validity is being invalidated too aggressively

What **not** to do:
- do **not** just increase `stale_after_ms`

---

#### 2. Split regime labels from hard block policy
Change from:
- `BALANCED => NO_TRADE`

to:
- hard blocks only for `{STALE, INVALID_BOOK, ILLIQUID_PROFILE_BLOCK, TOXIC_EXTREME}`
- `BALANCED` becomes soft and tradable under stricter execution policy

Concretely:
- `BALANCED` => passive-only + higher score threshold
- `BUY/SELL_CONTINUATION` => normal path
- `ABSORPTION` => optional reversal/fade profile later, or still no-trade if you want

---

#### 3. Remove duplicated gate structure and fix unreachable aggressive mode
This is critical.

Change:
- stop requiring the same 4-condition continuation template in both regime and setup
- make aggressive threshold reachable if aggressive is intended to exist

Concretely:
- candidate gate = `1 flow + 1 book`
- then score
- then execution

And fix:
- `aggressive_entry_score = 2.0` is currently above reachable score max

If you want aggressive enabled:
- either rescale score
- or set threshold in a reachable range, e.g. `1.2–1.5` depending on profile

If you do **not** want aggressive on some profiles:
- explicitly disable it by profile
- do not pretend the engine supports it

---

### First 3 tuning changes

#### 1. Tune thresholds by profile, not by symbol
Start with profile-level candidate gate thresholds:

For liquid-major profiles, test ranges like:
- `imbalance_trigger`: `0.08–0.10`
- `microprice_skew_trigger_ticks`: `0.03–0.05`
- `avi_trigger`: `0.05–0.08`

Do this only after architecture changes above.

---

#### 2. Lower or soften `min_fill_prob_passive`
Test:
- `0.40–0.50` on Binance liquid majors
- `0.35–0.45` on Hyperliquid liquid majors

Preferably:
- use it as a soft feature inside passive edge
- not a strict hard veto

---

#### 3. Replace global spread policy with profile policy
Start with:
- Binance majors: `max_spread_ticks = 1.5–2.0`
- Hyperliquid majors: `1.0–2.0`
- wide-spread instruments: disabled in this strategy

Do **not** try to “save” CL/BRENTOIL by just raising the spread cap under the current strategy.

---

### What NOT to change yet

#### A. Do not do symbol-by-symbol threshold fitting yet
Why:
- entry counts are sparse on several symbols
- this is classic overfitting territory
- especially dangerous on:
  - BTC/HYPE/SOL with zero entries
  - CL/BRENTOIL with small counts and negative net

Profile-level redesign first, symbol-level tuning later.

---

#### B. Do not relax `TOXIC` globally yet
`TOXIC` shares are only around `10–16%` on the liquid names.  
That is not your main blocker.

Your system is more obviously over-conservative in:
- `BALANCED`
- duplicated setup logic
- unreachable aggressive threshold
- false `STALE`

---

#### C. Do not enable more aggressive trading on Hyperliquid majors yet
Hyperliquid ETH already shows:
- raw positive markout
- net negative expectancy

That means cost structure is already hurting you.  
More aggressive trading there is more likely to worsen performance than improve it.

---

## Bottom line

Your hypothesis is **mostly right but incomplete**.

### What is over-conservative
- `BALANCED` as hard `NO_TRADE`
- duplicated 4-condition gating in both regime and setup
- hard `fill_prob >= 0.60` on MBP
- global spread policy across incompatible instruments
- aggressive path threshold that is actually unreachable

### What is appropriately defensive
- blocking true `STALE`
- blocking genuinely wide-spread instruments for this strategy class
- requiring fee-aware positive edge
- keeping `TOXIC` as a real blocker

### My final diagnosis
If I had to choose one label:

> **This is mainly an architecture/policy problem, with a significant venue-profile design defect.**

It is **not mainly a per-symbol tuning problem**.

If you want, next I can turn this into a **concrete redesign spec** with:
- revised regime policy
- revised candidate/score/execution decision tree
- profile configs for Binance / Hyperliquid majors / Hyperliquid wide-spread
- exact pseudo-code patch against your current `SignalEngine` and `RegimeClassifier`