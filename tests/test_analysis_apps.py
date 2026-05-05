import argparse

from orderbook_trading.apps.analyze_shadow_recording import build_strategy_cfg as build_analyze_cfg
from orderbook_trading.apps.aggregate_shadow_runs import parse_markout_horizons
from orderbook_trading.apps.compare_policy_profiles import (
    apply_config_overrides,
    build_base_strategy_cfg,
    parse_overrides,
    parse_profile_overrides,
)
from orderbook_trading.apps.replay_recording import build_strategy_cfg as build_replay_cfg
from orderbook_trading.apps.tune_shadow_strategy import build_strategy_cfg as build_tune_cfg
from orderbook_trading.strategy.config_overrides import format_override_args
from orderbook_trading.strategy.profiles import apply_strategy_profile


def test_analysis_and_replay_apps_propagate_cost_inputs_into_strategy_config() -> None:
    args = argparse.Namespace(
        symbol="xyz:CL",
        tick_size=0.001,
        maker_fee_bps=0.29,
        taker_fee_bps=0.29,
        aggressive_slippage_ticks=0.5,
    )

    for build_cfg in (build_analyze_cfg, build_replay_cfg, build_tune_cfg):
        cfg = build_cfg(args)
        assert cfg.symbol == "xyz:CL"
        assert cfg.tick_size == 0.001
        assert cfg.maker_fee_bps == 0.29
        assert cfg.taker_fee_bps == 0.29
        assert cfg.aggressive_slippage_ticks == 0.5


def test_compare_policy_profiles_builds_base_strategy_config_from_manifest_dataset() -> None:
    dataset = {
        "symbol": "ETHUSDC",
        "tick_size": 0.01,
        "maker_fee_bps": 0.0,
        "taker_fee_bps": 4.0,
    }
    cfg = build_base_strategy_cfg(dataset)

    assert cfg.strategy_profile == "default"
    assert cfg.symbol == "ETHUSDC"
    assert cfg.tick_size == 0.01
    assert cfg.maker_fee_bps == 0.0
    assert cfg.taker_fee_bps == 4.0


def test_compare_policy_profiles_parses_and_applies_overrides() -> None:
    global_overrides = parse_overrides(
        [
            "min_fill_prob_passive=0.5",
            "use_recv_time_for_freshness=true",
            "setup_gate_mode=flow_book",
            "max_spread_over_recent_median=2.0",
        ]
    )
    profile_overrides = parse_profile_overrides(["hyperliquid_hip3_wide.max_spread_ticks=7"])
    cfg = apply_strategy_profile(
        build_base_strategy_cfg(
            {
                "symbol": "xyz:CL",
                "tick_size": 0.001,
                "maker_fee_bps": 0.29,
                "taker_fee_bps": 0.86,
            }
        ),
        venue="hyperliquid",
    )

    applied = apply_config_overrides(cfg, global_overrides=global_overrides, profile_overrides=profile_overrides)

    assert applied.min_fill_prob_passive == 0.5
    assert applied.use_recv_time_for_freshness is True
    assert applied.setup_gate_mode == "flow_book"
    assert applied.max_spread_over_recent_median == 2.0
    assert applied.max_spread_ticks == 7.0


def test_format_override_args_round_trips_cli_shape() -> None:
    args = format_override_args(
        global_overrides={"setup_min_conditions": 3},
        profile_overrides={"hyperliquid_hip3_wide": {"min_expected_move_over_spread": 2.0}},
    )

    assert args == [
        "--override",
        "setup_min_conditions=3",
        "--profile-override",
        "hyperliquid_hip3_wide.min_expected_move_over_spread=2.0",
    ]


def test_parse_markout_horizons_supports_seconds_milliseconds_and_bare_seconds() -> None:
    assert parse_markout_horizons("100ms,500ms,1s,2s,300") == (100, 500, 1_000, 2_000, 300_000)
