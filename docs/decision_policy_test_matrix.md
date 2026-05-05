# Decision Policy Test Matrix

This file tracks which recommendations from:

- `docs/temp/claude.md`
- `docs/temp/gemini.md`
- `docs/temp/gpt54pro.md`

have already been tested, which were only partially tested, and which remain open.

## Status legend

- `done`: tested with replay and/or fresh shadow
- `partial`: one variant of the idea was tested, but important alternatives remain
- `open`: not tested yet

## Matrix

| Topic | Source(s) | Status | What was tested | Result | Next |
| --- | --- | --- | --- | --- | --- |
| Fix unreachable aggressive branch | claude, gpt54pro | done | Lowered `aggressive_entry_score` from `2.0` to `1.6` | Confirmed original threshold was above reachable score ceiling | Keep |
| Remove `BALANCED` hard block | claude, gemini, gpt54pro | done | Removed `BALANCED` from hard regime veto | Safe, but trade-frequency impact was small by itself | Keep |
| `BALANCED` as `passive-only` with stricter hurdle | gpt54pro | done | Tested `balanced_passive_only=true` with `balanced_passive_score_boost=0.2` across baseline pack | No effect on `ETHUSDC`; slightly worse on `HL ETH`; filtered `xyz:CL` entries and improved net slightly; mixed for `xyz:BRENTOIL` | Do not adopt globally; possible HIP-3 quality-filter variant only |
| Venue/profile split | claude, gemini, gpt54pro | done | Added `binance_liquid_major`, `hyperliquid_liquid_major`, `hyperliquid_hip3_wide` | Correct abstraction; helped clarify where costs/spread differ | Keep |
| Reduce passive fill-probability threshold | claude, gemini, gpt54pro | done | Lowered `min_fill_prob_passive` in replay experiments | No material effect on baseline pack | Keep result; do not prioritize threshold-only variants |
| Remove fill-probability hard veto entirely | claude, gpt54pro | done | Disabled `use_passive_fill_prob_hard_gate` in feature-replay compare across baseline pack | No change in accepted entries or expected net for `ETHUSDC`, `HL ETH`, `xyz:CL`, `xyz:BRENTOIL`; only `ETHUSDC` action counts shifted without increasing accepted entries | Reject as primary blocker |
| Relax setup gate from `4-of-4` to `3-of-4` | claude, gemini | done | `setup_min_conditions=3` | Increases trade count, but too broad globally | Do not adopt globally |
| Replace setup gate with `1 flow + 1 book + score` | gemini, gpt54pro | done | Added `setup_gate_mode=flow_book` and replayed across baseline pack | Bad for `ETHUSDC`; modest improvement but still negative for `HL ETH`; improved `xyz:CL`; strongly improved `xyz:BRENTOIL` | Do not adopt globally; candidate for Hyperliquid-only / HIP-3-focused profiles |
| HIP-3 spread-aware filter | claude, gpt54pro | partial | Tested `min_expected_move_over_spread=2.0` with `setup=3` on HIP-3 | Helped `xyz:BRENTOIL`, did not rescue `xyz:CL` | Keep as candidate profile rule |
| Dynamic spread policy using rolling median / relative spread | claude, gpt54pro | done | Tested `hyperliquid_hip3_wide.max_spread_over_recent_median=1.5` with rolling recent median spread annotation in feature replay | Reduced `ILLIQUID` heavily, but only marginally increased entries and worsened or failed to improve net on `xyz:CL` / `xyz:BRENTOIL` | Reject as primary isolated fix |
| Profile-specific aggressive policy | gpt54pro | partial | Made aggressive reachable globally, then explicitly disabled aggressive on Hyperliquid profiles (`aggressive_entry_score=99`) in replay | No effect on `HL ETH`, `xyz:CL`, or `xyz:BRENTOIL`; current baseline pack has no accepted aggressive entries there | Only revisit if future datasets start producing aggressive candidates, especially on Binance majors |
| Audit Binance `STALE` path before loosening thresholds | claude, gpt54pro | done | First-pass audit on fresh `ETHUSDC` run plus `recv_ts` freshness A/B replay | Most stale states are latency-based, not missing-spread based; `recv_ts` freshness did not improve entries/net | Reject direct freshness-timebase switch; inspect deeper freshness pipeline later if needed |
| Raise `stale_after_ms` directly | claude, gpt54pro | intentionally not tested | Skipped on purpose | Both reviews warned this could hide a pipeline/freshness bug | Do not do before stale-path fix |
| Per-symbol tuning | all three indirectly | intentionally not tested | Skipped on purpose | Too early and too easy to overfit | Keep deferred |
| Fresh shadow confirmation for `xyz:BRENTOIL` | internal next step from replay | done | Running fresh Hyperliquid shadow with Step 6 profile overrides | Data quality good; edge currently weak/unstable live | Continue watching |
| Fresh shadow confirmation for `ETHUSDC` control | internal | done | Running fresh Binance shadow | Remains the strongest control symbol | Continue watching |
| Fresh shadow confirmation for `xyz:CL` under new policy | claude | open | Not run after latest profile experiments | Offline still negative | Low priority |

## Why not every suggestion was tested in the first pass

Several recommendations were not independent tests. They were alternative variants of the same design axis:

- `BALANCED` unblock vs `BALANCED passive-only`
- lower `min_fill_prob_passive` vs remove fill-probability hard veto
- `3-of-4` vs `1 flow + 1 book + score`
- absolute spread cap/profile cap vs dynamic spread-relative policy

The first pass intentionally tested one representative change per axis before expanding into second-wave variants. That reduced attribution ambiguity and avoided changing multiple correlated gates at once.

## Immediate next tests

1. Revisit deeper stale-pipeline instrumentation only if Binance live confirmation continues to show excessive `STALE`.
