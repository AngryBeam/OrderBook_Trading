import json
from pathlib import Path

from orderbook_trading.analysis.paper_run_report import build_paper_run_report


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _write_ndjson(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def test_build_paper_run_report_summarizes_funnel_orders_and_trades(tmp_path: Path) -> None:
    record_dir = tmp_path / "xyz__BRENTOIL"
    record_dir.mkdir()
    _write_json(
        tmp_path / "manifest.json",
        {
            "mode": "paper",
            "venue": "hyperliquid",
            "symbols": [
                {
                    "coin": "xyz:BRENTOIL",
                    "record_dir": str(record_dir),
                    "tick_size": 0.01,
                }
            ],
        },
    )
    _write_json(
        tmp_path / "health.json",
        {
            "symbols": {
                "xyz:BRENTOIL": {
                    "decisions": 100,
                    "entries": 10,
                    "entry_fills": 1,
                    "completed_trades": 1,
                    "canceled_orders": 1,
                }
            }
        },
    )
    _write_ndjson(
        record_dir / "orders.ndjson",
        [
            {"event_type": "entry_submitted", "client_order_id": "a", "tag": "LONG_PASSIVE", "submit_ts": 1_000},
            {"event_type": "entry_canceled", "client_order_id": "a", "done_ts": 1_500, "cancel_reason": "decision_no_trade"},
            {"event_type": "entry_submitted", "client_order_id": "b", "tag": "SHORT_PASSIVE", "submit_ts": 2_000},
            {"event_type": "fill", "client_order_id": "b", "is_entry": True, "done_ts": 2_250},
        ],
    )
    _write_ndjson(
        record_dir / "trades.ndjson",
        [
            {
                "gross_pnl": 0.002,
                "fees": 0.0005,
                "net_pnl": 0.0015,
                "holding_ms": 250,
            }
        ],
    )

    report = build_paper_run_report(run_dir=tmp_path)
    symbol = report["symbols"][0]

    assert symbol["funnel"]["entry_signal_rate"] == 0.1
    assert symbol["funnel"]["entry_fill_rate_vs_submitted"] == 0.5
    assert symbol["funnel"]["entry_orders_canceled"] == 1
    assert symbol["funnel"]["entry_cancel_to_submitted_rate"] == 0.5
    assert symbol["orders"]["entry_cancel_reason_counts"] == {"decision_no_trade": 1}
    assert symbol["orders"]["entry_terminal_states"] == {"canceled": 1, "filled": 1}
    assert symbol["orders"]["cancel_age_ms"]["p50"] == 500.0
    assert symbol["orders"]["fill_age_ms"]["p50"] == 250.0
    assert symbol["trades"]["win_rate"] == 1.0
    assert symbol["trades"]["net_pnl"] == 0.0015
