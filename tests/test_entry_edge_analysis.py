import json
from pathlib import Path

from orderbook_trading.analysis.entry_edge_analysis import (
    FeeSchedule,
    _annotate_recent_median_spread_ticks,
    analyze_entry_edges,
    analyze_entry_edges_many,
    analyze_policy_from_features,
    analyze_policy_from_features_with_recv_time_freshness,
    analyze_policy_from_market,
    manifest_symbol_name,
)
from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.core.types import BookSnapshot, TradePrint
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.regime_classifier import RegimeClassifier


def _write_ndjson(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n", encoding="utf-8")


def test_analyze_entry_edges_respects_passive_fill_delay_and_probability(tmp_path: Path) -> None:
    _write_ndjson(
        tmp_path / "features.ndjson",
        [
            {
                "ts": 1_000,
                "mid": 100.0,
                "spread_ticks": 1.0,
                "fill_eta_bid1_ms": 500.0,
                "fill_prob_bid1_2s": 0.5,
            },
            {
                "ts": 1_500,
                "mid": 101.0,
                "spread_ticks": 1.0,
                "fill_eta_bid1_ms": 500.0,
                "fill_prob_bid1_2s": 0.5,
            },
            {
                "ts": 2_000,
                "mid": 103.0,
                "spread_ticks": 1.0,
                "fill_eta_bid1_ms": 500.0,
                "fill_prob_bid1_2s": 0.5,
            },
        ],
    )
    _write_ndjson(
        tmp_path / "decisions.ndjson",
        [
            {"action": "LONG_PASSIVE"},
            {"action": "NO_TRADE"},
            {"action": "NO_TRADE"},
        ],
    )

    summary = analyze_entry_edges(
        record_dir=tmp_path,
        symbol="TEST",
        tick_size=1.0,
        fee_schedule=FeeSchedule(maker_fee_bps=0.0, taker_fee_bps=4.0),
        markout_horizons_ms=(500, 1_000),
    )

    assert summary.entry_count == 1
    assert summary.horizon_sample_counts == {500: 1, 1_000: 1}
    assert summary.avg_raw_ticks[500] == 0.0
    assert summary.avg_raw_ticks[1_000] == 2.0
    assert summary.avg_expected_net_ticks[1_000] == 1.0


def test_analyze_entry_edges_excludes_unfilled_passive_entries(tmp_path: Path) -> None:
    _write_ndjson(
        tmp_path / "features.ndjson",
        [
            {
                "ts": 1_000,
                "mid": 100.0,
                "spread_ticks": 1.0,
                "fill_eta_bid1_ms": 3_000.0,
                "fill_prob_bid1_2s": 0.8,
            },
        ],
    )
    _write_ndjson(tmp_path / "decisions.ndjson", [{"action": "LONG_PASSIVE"}])

    summary = analyze_entry_edges(
        record_dir=tmp_path,
        symbol="TEST",
        tick_size=1.0,
        fee_schedule=FeeSchedule(maker_fee_bps=0.0, taker_fee_bps=4.0),
        markout_horizons_ms=(1_000,),
        passive_fill_horizon_ms=2_000,
    )

    assert summary.entry_count == 0


def test_manifest_symbol_name_supports_coin_and_symbol_keys() -> None:
    assert manifest_symbol_name({"coin": "xyz:CL"}) == "xyz:CL"
    assert manifest_symbol_name({"symbol": "ETHUSDC"}) == "ETHUSDC"


def test_analyze_entry_edges_many_aggregates_multiple_record_dirs(tmp_path: Path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    left.mkdir()
    right.mkdir()

    _write_ndjson(
        left / "features.ndjson",
        [
            {"ts": 1_000, "mid": 100.0, "spread_ticks": 1.0, "fill_eta_bid1_ms": 0.0, "fill_prob_bid1_2s": 1.0},
            {"ts": 2_000, "mid": 101.0, "spread_ticks": 1.0, "fill_eta_bid1_ms": 0.0, "fill_prob_bid1_2s": 1.0},
        ],
    )
    _write_ndjson(left / "decisions.ndjson", [{"action": "LONG_PASSIVE"}, {"action": "NO_TRADE"}])

    _write_ndjson(
        right / "features.ndjson",
        [
            {"ts": 1_000, "mid": 200.0, "spread_ticks": 2.0, "fill_eta_bid1_ms": 0.0, "fill_prob_bid1_2s": 1.0},
            {"ts": 2_000, "mid": 202.0, "spread_ticks": 2.0, "fill_eta_bid1_ms": 0.0, "fill_prob_bid1_2s": 1.0},
        ],
    )
    _write_ndjson(right / "decisions.ndjson", [{"action": "LONG_PASSIVE"}, {"action": "NO_TRADE"}])

    summary = analyze_entry_edges_many(
        record_dirs=[left, right],
        symbol="TEST",
        tick_size=1.0,
        fee_schedule=FeeSchedule(maker_fee_bps=0.0, taker_fee_bps=4.0),
        markout_horizons_ms=(1_000,),
    )

    assert summary.entry_count == 2
    assert summary.action_counts == {"LONG_PASSIVE": 2}
    assert summary.horizon_sample_counts == {1_000: 2}
    assert summary.avg_raw_ticks[1_000] == 1.5


def test_analyze_policy_from_features_redecides_actions_from_feature_rows(tmp_path: Path) -> None:
    _write_ndjson(
        tmp_path / "features.ndjson",
        [
            {
                "symbol": "TEST",
                "ts": 1_000,
                "mid": 100.0,
                "spread_ticks": 1.0,
                "stale": False,
                "book_speed_100ms": 1.0,
                "buy_aggr_vol_500ms": 1.0,
                "sell_aggr_vol_500ms": 0.0,
                "imbalance_5": 0.24,
                "microprice_skew_ticks": 0.16,
                "ofi_500ms": 1_000.0,
                "avi_500ms": 0.20,
                "etd_bid_1_3_ms": 100.0,
                "etd_ask_1_3_ms": 2_000.0,
                "fill_prob_bid1_2s": 1.0,
                "fill_eta_bid1_ms": 0.1,
                "spoof_bid": 0.0,
                "spoof_ask": 0.0,
                "absorb_ask": 0.0,
            },
            {
                "symbol": "TEST",
                "ts": 2_000,
                "mid": 102.0,
                "spread_ticks": 1.0,
                "stale": False,
                "book_speed_100ms": 1.0,
                "buy_aggr_vol_500ms": 1.0,
                "sell_aggr_vol_500ms": 0.0,
            },
        ],
    )

    summary = analyze_policy_from_features(
        record_dir=tmp_path,
        cfg=StrategyConfig(symbol="TEST", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0),
        fee_schedule=FeeSchedule(maker_fee_bps=0.0, taker_fee_bps=0.0),
        markout_horizons_ms=(1_000,),
    )

    assert summary.action_counts["LONG_PASSIVE"] == 1
    assert summary.regime_counts["BALANCED"] == 2
    assert summary.entry_summary.entry_count == 1
    assert summary.entry_summary.avg_raw_ticks[1_000] == 2.0


def test_annotate_recent_median_spread_ticks_tracks_rolling_median() -> None:
    rows = _annotate_recent_median_spread_ticks(
        [
            {"ts": 1_000, "spread_ticks": 2.0},
            {"ts": 2_000, "spread_ticks": 4.0},
            {"ts": 3_000, "spread_ticks": 6.0},
            {"ts": 7_500, "spread_ticks": 10.0},
        ],
        window_ms=3_000,
    )

    assert rows[0]["recent_median_spread_ticks"] == 2.0
    assert rows[1]["recent_median_spread_ticks"] == 3.0
    assert rows[2]["recent_median_spread_ticks"] == 4.0
    assert rows[3]["recent_median_spread_ticks"] == 10.0


def test_relative_spread_gate_uses_recent_median_when_configured() -> None:
    cfg = StrategyConfig(
        symbol="TEST",
        tick_size=1.0,
        max_spread_ticks=2.0,
        max_spread_over_recent_median=2.0,
    )
    feat = FeatureSnapshot(
        symbol="TEST",
        ts=1_000,
        spread_ticks=3.0,
        recent_median_spread_ticks=2.0,
        stale=False,
        book_speed_100ms=1.0,
        buy_aggr_vol_500ms=1.0,
        sell_aggr_vol_500ms=0.0,
    )

    assert RegimeClassifier(cfg).classify(feat) == "BALANCED"


def test_analyze_policy_from_market_respects_recv_time_freshness_mode(tmp_path: Path) -> None:
    with Recorder(tmp_path) as recorder:
        recorder.log_market_event(
            "book_snapshot",
            BookSnapshot(
                symbol="TEST",
                bids=[(100.0, 10.0)],
                asks=[(101.0, 10.0)],
                seq=1,
                exchange_ts=1_000,
                recv_ts=3_000,
                mono_ts=3_000,
            ),
        )
        recorder.log_market_event(
            "trade",
            TradePrint(
                symbol="TEST",
                price=101.0,
                qty=1.0,
                side="BUY",
                exchange_ts=6_000,
                recv_ts=3_200,
                mono_ts=3_200,
            ),
        )

    stale_summary = analyze_policy_from_market(
        record_dir=tmp_path,
        cfg=StrategyConfig(symbol="TEST", tick_size=1.0, stale_after_ms=2_000.0, use_recv_time_for_freshness=False),
        fee_schedule=FeeSchedule(maker_fee_bps=0.0, taker_fee_bps=0.0),
        markout_horizons_ms=(1_000,),
    )
    recv_summary = analyze_policy_from_market(
        record_dir=tmp_path,
        cfg=StrategyConfig(symbol="TEST", tick_size=1.0, stale_after_ms=2_000.0, use_recv_time_for_freshness=True),
        fee_schedule=FeeSchedule(maker_fee_bps=0.0, taker_fee_bps=0.0),
        markout_horizons_ms=(1_000,),
    )

    assert stale_summary.regime_counts["STALE"] >= 1
    assert recv_summary.regime_counts.get("STALE", 0) == 0


def test_analyze_policy_from_features_with_recv_time_freshness_recomputes_stale_from_market(tmp_path: Path) -> None:
    _write_ndjson(
        tmp_path / "features.ndjson",
        [
            {
                "symbol": "TEST",
                "ts": 1_000,
                "mid": 100.0,
                "best_bid": 99.0,
                "best_ask": 101.0,
                "spread_ticks": 2.0,
                "latency_ms": 2_500.0,
                "stale": True,
                "book_speed_100ms": 1.0,
                "buy_aggr_vol_500ms": 1.0,
                "sell_aggr_vol_500ms": 0.0,
            }
        ],
    )
    _write_ndjson(
        tmp_path / "market.ndjson",
        [
            {
                "stream": "trade",
                "data": {
                    "symbol": "TEST",
                        "price": 101.0,
                        "qty": 1.0,
                        "side": "BUY",
                        "exchange_ts": 1_000,
                        "recv_ts": 0,
                        "mono_ts": 0,
                    },
                }
            ],
    )

    summary = analyze_policy_from_features_with_recv_time_freshness(
        record_dir=tmp_path,
        cfg=StrategyConfig(symbol="TEST", tick_size=1.0, stale_after_ms=2_000.0),
        fee_schedule=FeeSchedule(maker_fee_bps=0.0, taker_fee_bps=0.0),
        markout_horizons_ms=(1_000,),
    )

    assert summary.regime_counts.get("STALE", 0) == 0
