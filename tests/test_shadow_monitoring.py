import json

from orderbook_trading.apps.shadow_monitoring import ShadowRunMonitor, SymbolRuntimeStats


def test_shadow_run_monitor_stops_on_entry_target(tmp_path) -> None:
    stats = {"ETHUSDC": SymbolRuntimeStats(symbol="ETHUSDC", entries=5)}
    monitor = ShadowRunMonitor(
        record_root=tmp_path,
        symbol_stats=stats,
        health_interval_ms=10_000,
        target_entries_per_symbol=5,
        max_record_root_mb=0.0,
    )

    payload = monitor.write_health(status="running")

    assert monitor._should_stop(payload) is True
    written = json.loads((tmp_path / "health.json").read_text(encoding="utf-8"))
    assert written["symbols"]["ETHUSDC"]["entries"] == 5


def test_shadow_run_monitor_stops_on_disk_limit(tmp_path) -> None:
    (tmp_path / "data.bin").write_bytes(b"x" * 2048)
    stats = {"BTC": SymbolRuntimeStats(symbol="BTC")}
    monitor = ShadowRunMonitor(
        record_root=tmp_path,
        symbol_stats=stats,
        health_interval_ms=10_000,
        target_entries_per_symbol=0,
        max_record_root_mb=0.001,
    )

    payload = monitor.write_health(status="running")

    assert monitor._should_stop(payload) is True
