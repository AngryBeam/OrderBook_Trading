import json
from pathlib import Path

from orderbook_trading.analysis.paper_fill_markout import analyze_paper_fill_markouts


def _write_ndjson(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def test_analyze_paper_fill_markouts_groups_entry_actions_and_subtracts_fee(tmp_path: Path) -> None:
    _write_ndjson(
        tmp_path / "features.ndjson",
        [
            {"ts": 1_000, "mid": 100.0},
            {"ts": 2_000, "mid": 101.0},
            {"ts": 3_000, "mid": 98.0},
        ],
    )
    _write_ndjson(
        tmp_path / "fills.ndjson",
        [
            {
                "is_entry": True,
                "post_only": True,
                "side": "BUY",
                "price": 100.0,
                "qty": 1.0,
                "fee": 0.5,
                "timestamp": 1_000,
            },
            {
                "is_entry": True,
                "post_only": False,
                "side": "SELL",
                "price": 100.0,
                "qty": 1.0,
                "fee": 0.0,
                "timestamp": 1_000,
            },
            {
                "is_entry": False,
                "post_only": True,
                "side": "BUY",
                "price": 100.0,
                "qty": 1.0,
                "fee": 0.0,
                "timestamp": 1_000,
            },
        ],
    )

    summary = analyze_paper_fill_markouts(
        record_dir=tmp_path,
        symbol="TEST",
        tick_size=1.0,
        markout_horizons_ms=(1_000, 2_000),
    )

    assert summary.entry_fill_count == 2
    assert summary.action_counts == {"LONG_PASSIVE": 1, "SHORT_AGGRESSIVE": 1}
    assert summary.avg_raw_ticks[1_000] == 0.0
    assert summary.avg_net_ticks[1_000] == -0.25
    assert summary.avg_raw_ticks[2_000] == 0.0
    assert summary.avg_net_ticks[2_000] == -0.25
    assert summary.median_fee_ticks == 0.25

