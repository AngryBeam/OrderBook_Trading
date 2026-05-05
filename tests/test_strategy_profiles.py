from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.profiles import apply_strategy_profile, infer_strategy_profile


def test_infer_strategy_profile_uses_venue_and_symbol_class() -> None:
    assert infer_strategy_profile(venue="binance_usdm", symbol="ETHUSDC") == "binance_liquid_major"
    assert infer_strategy_profile(venue="hyperliquid", symbol="ETH") == "hyperliquid_liquid_major"
    assert infer_strategy_profile(venue="hyperliquid", symbol="xyz:CL") == "hyperliquid_hip3_wide"


def test_apply_strategy_profile_overrides_config() -> None:
    cfg = StrategyConfig(symbol="xyz:CL", tick_size=0.001, maker_fee_bps=0.29, taker_fee_bps=0.86)
    profiled = apply_strategy_profile(cfg, venue="hyperliquid")

    assert profiled.strategy_profile == "hyperliquid_hip3_wide"
    assert profiled.max_spread_ticks == 8.0
    assert profiled.stale_after_ms == 3_000.0
    assert profiled.min_fill_prob_passive == 0.55
    assert profiled.passive_entry_score == 1.2
    assert profiled.aggressive_entry_score == 1.6
    assert profiled.maker_fee_bps == 0.29
    assert profiled.taker_fee_bps == 0.86
