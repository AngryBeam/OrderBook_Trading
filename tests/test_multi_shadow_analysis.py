from pathlib import Path

from orderbook_trading.apps.analyze_multi_shadow_run import (
    build_scenarios,
    manifest_symbol_name,
    ranking_rows,
    summarize_best_raw_edge,
    summarize_market_stats,
)


def test_build_scenarios_supports_fee_zero_variants() -> None:
    scenarios = build_scenarios(["actual", "maker_zero", "all_zero"], maker_fee_bps=1.44, taker_fee_bps=2.0)
    assert [(item.name, item.maker_fee_bps, item.taker_fee_bps) for item in scenarios] == [
        ("actual", 1.44, 2.0),
        ("maker_zero", 0.0, 2.0),
        ("all_zero", 0.0, 0.0),
    ]


def test_summarize_market_stats_reads_feature_file(tmp_path: Path) -> None:
    features_path = tmp_path / "features.ndjson"
    features_path.write_text(
        "\n".join(
            [
                '{"mid":100.0,"spread_ticks":1.0}',
                '{"mid":101.0,"spread_ticks":3.0}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    stats = summarize_market_stats(tmp_path)
    assert stats["mid"]["median"] == 100.5
    assert stats["spread_ticks"]["median"] == 2.0
    assert stats["spread_ticks"]["pct_le_2"] == 0.5


def test_summarize_best_raw_edge_picks_best_side() -> None:
    summary = summarize_best_raw_edge(
        {
            "long": {
                "1.0-1.2": {"avg_1000ms_ticks": 1.0, "positive_rate_1000ms": 0.5},
                "1.2-1.5": {"avg_1000ms_ticks": 2.0, "positive_rate_1000ms": 0.6},
                "1.5-2.0": {"avg_1000ms_ticks": 3.0, "positive_rate_1000ms": 0.7},
                ">=2.0": {"avg_1000ms_ticks": 0.0, "positive_rate_1000ms": 0.0},
            },
            "short": {
                "1.0-1.2": {"avg_1000ms_ticks": 1.5, "positive_rate_1000ms": 0.5},
                "1.2-1.5": {"avg_1000ms_ticks": 2.5, "positive_rate_1000ms": 0.6},
                "1.5-2.0": {"avg_1000ms_ticks": 4.0, "positive_rate_1000ms": 0.8},
                ">=2.0": {"avg_1000ms_ticks": 0.0, "positive_rate_1000ms": 0.0},
            },
        }
    )
    assert summary["best_side"] == "short"
    assert summary["best_avg_1000ms_ticks"] == 4.0


def test_ranking_rows_sorts_raw_and_execution_views() -> None:
    symbols = [
        {
            "symbol": "A",
            "raw_edge": {"best_side": "long", "best_avg_1000ms_ticks": 2.0},
            "market_stats": {"spread_ticks": {"median": 1.0}, "mid": {"median": 100.0}},
            "scenarios": {"actual": {"entry_count": 0, "best_net_1000ms": 0.0}},
        },
        {
            "symbol": "B",
            "raw_edge": {"best_side": "short", "best_avg_1000ms_ticks": 4.0},
            "market_stats": {"spread_ticks": {"median": 3.0}, "mid": {"median": 50.0}},
            "scenarios": {"actual": {"entry_count": 3, "best_net_1000ms": 1.0}},
        },
    ]
    assert ranking_rows(symbols, raw=True)[0]["symbol"] == "B"
    assert ranking_rows(symbols, scenario_name="actual")[0]["symbol"] == "B"


def test_manifest_symbol_name_supports_coin_and_symbol_keys() -> None:
    assert manifest_symbol_name({"coin": "xyz:CL"}) == "xyz:CL"
    assert manifest_symbol_name({"symbol": "ETHUSDC"}) == "ETHUSDC"
