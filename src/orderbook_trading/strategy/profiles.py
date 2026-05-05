"""Venue-aware strategy profile helpers."""

from __future__ import annotations

from dataclasses import replace

from orderbook_trading.settings import StrategyConfig


PROFILE_DEFAULTS: dict[str, dict[str, float]] = {
    "default": {},
    "binance_liquid_major": {
        "max_spread_ticks": 2.0,
        "stale_after_ms": 2_000.0,
        "min_fill_prob_passive": 0.55,
        "passive_entry_score": 1.2,
        "aggressive_entry_score": 1.6,
        "score_to_expected_move_ticks": 3.0,
    },
    "hyperliquid_liquid_major": {
        "max_spread_ticks": 3.0,
        "stale_after_ms": 2_000.0,
        "min_fill_prob_passive": 0.55,
        "passive_entry_score": 1.2,
        "aggressive_entry_score": 1.6,
        "score_to_expected_move_ticks": 3.0,
    },
    "hyperliquid_hip3_wide": {
        "max_spread_ticks": 8.0,
        "stale_after_ms": 3_000.0,
        "min_fill_prob_passive": 0.55,
        "passive_entry_score": 1.2,
        "aggressive_entry_score": 1.6,
        "score_to_expected_move_ticks": 3.0,
    },
}


def infer_strategy_profile(*, venue: str | None, symbol: str) -> str:
    normalized_venue = (venue or "").strip().lower()
    if normalized_venue == "binance_usdm":
        return "binance_liquid_major"
    if normalized_venue == "hyperliquid":
        if ":" in symbol:
            return "hyperliquid_hip3_wide"
        return "hyperliquid_liquid_major"
    if ":" in symbol:
        return "hyperliquid_hip3_wide"
    return "default"


def apply_strategy_profile(
    cfg: StrategyConfig,
    *,
    profile_name: str | None = None,
    venue: str | None = None,
) -> StrategyConfig:
    resolved_profile = profile_name or infer_strategy_profile(venue=venue, symbol=cfg.symbol)
    overrides = PROFILE_DEFAULTS.get(resolved_profile)
    if overrides is None:
        raise ValueError(f"Unknown strategy profile: {resolved_profile}")
    return replace(cfg, strategy_profile=resolved_profile, **overrides)
