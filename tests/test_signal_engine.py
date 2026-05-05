from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.signal_engine import SignalEngine


def test_signal_engine_blocks_negative_cost_aggressive_entry() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0, taker_fee_bps=250.0, score_to_expected_move_ticks=1.0)
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=5.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.5,
        microprice_skew_ticks=0.5,
        ofi_500ms=10.0,
        avi_500ms=1.0,
        fill_prob_bid1_2s=0.0,
        fill_eta_bid1_ms=10_000.0,
        etd_ask_1_3_ms=1.0,
        score_long=2.5,
        score_short=0.0,
    )
    assert engine.choose_execution_mode(feat, "BUY") == "NO_TRADE"


def test_signal_engine_can_reach_aggressive_entry_with_default_config() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0, aggressive_slippage_ticks=0.0)
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=5.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.20,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.0,
        fill_eta_bid1_ms=5_000.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    decision = engine.decide(feat)

    assert decision.action == "LONG_AGGRESSIVE"
    assert decision.score_long >= cfg.aggressive_entry_score


def test_signal_engine_can_disable_aggressive_entries_globally() -> None:
    cfg = StrategyConfig(
        symbol="BTC",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        aggressive_slippage_ticks=0.0,
        allow_aggressive_entries=False,
    )
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=5.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.20,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.0,
        fill_eta_bid1_ms=5_000.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.decide(feat).action == "NO_TRADE"


def test_signal_engine_does_not_hard_block_balanced_regime() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0, aggressive_slippage_ticks=0.0)
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BALANCED",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.20,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.0,
        fill_eta_bid1_ms=5_000.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    decision = engine.decide(feat)

    assert decision.action == "LONG_AGGRESSIVE"
    assert "REGIME_BLOCK" not in decision.reason_codes


def test_signal_engine_can_force_balanced_regime_to_passive_only() -> None:
    cfg = StrategyConfig(
        symbol="BTC",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        aggressive_slippage_ticks=0.0,
        balanced_passive_only=True,
    )
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BALANCED",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.20,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.0,
        fill_eta_bid1_ms=5_000.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    decision = engine.decide(feat)

    assert decision.action == "NO_TRADE"


def test_signal_engine_can_apply_higher_balanced_passive_score_hurdle() -> None:
    cfg = StrategyConfig(
        symbol="BTC",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        aggressive_slippage_ticks=0.0,
        balanced_passive_only=True,
        balanced_passive_score_boost=0.2,
    )
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BALANCED",
        imbalance_5=0.20,
        microprice_skew_ticks=0.12,
        ofi_500ms=12.0,
        avi_500ms=0.12,
        etd_bid_1_3_ms=1_500.0,
        etd_ask_1_3_ms=500.0,
        fill_prob_bid1_2s=0.8,
        fill_eta_bid1_ms=0.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.decide(feat).action == "NO_TRADE"

    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BALANCED",
        imbalance_5=0.20,
        microprice_skew_ticks=0.12,
        ofi_500ms=12.0,
        avi_500ms=0.16,
        etd_bid_1_3_ms=1_500.0,
        etd_ask_1_3_ms=500.0,
        fill_prob_bid1_2s=0.8,
        fill_eta_bid1_ms=0.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.decide(feat).action == "LONG_PASSIVE"


def test_signal_engine_accepts_zero_fill_eta_for_passive_entry() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0, aggressive_slippage_ticks=0.0)
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.20,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.8,
        fill_eta_bid1_ms=0.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
        score_long=1.3,
        score_short=0.0,
    )

    assert engine.choose_execution_mode(feat, "BUY") == "LONG_PASSIVE"


def test_signal_engine_can_disable_passive_fill_probability_hard_gate() -> None:
    cfg = StrategyConfig(
        symbol="BTC",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        aggressive_slippage_ticks=0.0,
        adverse_cost_ticks=0.0,
        use_passive_fill_prob_hard_gate=False,
    )
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=5.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.20,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.5,
        fill_eta_bid1_ms=0.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
        score_long=1.3,
        score_short=0.0,
    )

    assert engine.choose_execution_mode(feat, "BUY") == "LONG_PASSIVE"


def test_signal_engine_still_blocks_toxic_regime() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0, aggressive_slippage_ticks=0.0)
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="TOXIC",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.20,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.0,
        fill_eta_bid1_ms=5_000.0,
        spoof_bid=0.8,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    decision = engine.decide(feat)

    assert decision.action == "NO_TRADE"
    assert decision.reason_codes == ["REGIME_BLOCK"]


def test_signal_engine_default_setup_gate_requires_four_of_four() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0)
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.0,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.0,
        fill_eta_bid1_ms=5_000.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.long_setup(feat) is False
    assert engine.decide(feat).action == "NO_TRADE"


def test_signal_engine_three_of_four_setup_gate_allows_entry() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0, setup_min_conditions=3)
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.0,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.8,
        fill_eta_bid1_ms=10.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.long_setup(feat) is True
    assert engine.decide(feat).action == "LONG_PASSIVE"


def test_signal_engine_flow_book_gate_allows_one_book_and_one_flow() -> None:
    cfg = StrategyConfig(
        symbol="BTC",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        setup_gate_mode="flow_book",
    )
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.0,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.8,
        fill_eta_bid1_ms=10.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.long_setup(feat) is True
    assert engine.decide(feat).action == "LONG_PASSIVE"


def test_signal_engine_flow_book_gate_blocks_without_flow_confirmation() -> None:
    cfg = StrategyConfig(
        symbol="BTC",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        setup_gate_mode="flow_book",
    )
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=1.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=0.0,
        avi_500ms=0.0,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.8,
        fill_eta_bid1_ms=10.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.long_setup(feat) is False
    assert engine.decide(feat).action == "NO_TRADE"


def test_signal_engine_blocks_when_expected_move_to_spread_ratio_is_too_low() -> None:
    cfg = StrategyConfig(
        symbol="BTC",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        setup_min_conditions=3,
        min_expected_move_over_spread=2.0,
    )
    engine = SignalEngine(cfg)
    feat = FeatureSnapshot(
        symbol="BTC",
        ts=1_000,
        mid=100.0,
        spread_ticks=5.0,
        regime="BUY_CONTINUATION",
        imbalance_5=0.24,
        microprice_skew_ticks=0.16,
        ofi_500ms=1_000.0,
        avi_500ms=0.0,
        etd_bid_1_3_ms=2_000.0,
        etd_ask_1_3_ms=100.0,
        fill_prob_bid1_2s=0.8,
        fill_eta_bid1_ms=10.0,
        spoof_bid=0.0,
        spoof_ask=0.0,
        absorb_ask=0.0,
    )

    assert engine.long_setup(feat) is True
    assert engine.decide(feat).action == "NO_TRADE"
