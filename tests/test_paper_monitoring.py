import json

from orderbook_trading.apps.paper_monitoring import PaperRunMonitor, PaperSymbolRuntimeStats


def test_paper_run_monitor_stops_on_fill_target(tmp_path) -> None:
    stats = {"xyz:BRENTOIL": PaperSymbolRuntimeStats(symbol="xyz:BRENTOIL", fills=5)}
    monitor = PaperRunMonitor(
        record_root=tmp_path,
        symbol_stats=stats,
        health_interval_ms=10_000,
        target_fills_per_symbol=5,
        max_record_root_mb=0.0,
    )

    payload = monitor.write_health(status="running")

    assert monitor._should_stop(payload) is True
    written = json.loads((tmp_path / "health.json").read_text(encoding="utf-8"))
    assert written["symbols"]["xyz:BRENTOIL"]["fills"] == 5


def test_paper_runtime_stats_compute_net_pnl() -> None:
    stats = PaperSymbolRuntimeStats(symbol="ETH")
    stats.record_fill(ts=1_000, price=100.0, fee=0.25, is_entry=True)
    stats.update_position(qty=1.0, avg_price=100.0, realized_pnl=2.0, unrealized_pnl=3.0, last_mid=103.0)

    assert stats.fees_paid == 0.25
    assert stats.net_pnl == 4.75

