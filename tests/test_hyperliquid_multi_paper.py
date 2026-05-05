from pathlib import Path

from orderbook_trading.adapters.hyperliquid.rules import HyperliquidSymbolInfo
from orderbook_trading.apps.hyperliquid_multi_paper import (
    DEFAULT_PAPER_COINS,
    build_run_manifest,
    build_strategy_config,
    sanitize_coin_for_path,
)


def test_hyperliquid_paper_sanitize_coin_for_path_handles_hip3_symbol() -> None:
    assert sanitize_coin_for_path("xyz:SP500") == "xyz__SP500"


def test_hyperliquid_paper_build_strategy_config_uses_symbol_metadata() -> None:
    info = HyperliquidSymbolInfo(
        coin="xyz:BRENTOIL",
        asset_id=110030,
        sz_decimals=3,
        tick_size=0.001,
        maker_fee_bps=0.29,
        taker_fee_bps=0.86,
    )
    cfg = build_strategy_config(info)
    assert cfg.symbol == "xyz:BRENTOIL"
    assert cfg.tick_size == 0.001
    assert cfg.base_order_qty == 0.001
    assert cfg.maker_fee_bps == 0.29
    assert cfg.taker_fee_bps == 0.86


def test_hyperliquid_paper_manifest_includes_target_fills_and_record_dirs(tmp_path: Path) -> None:
    infos = [
        HyperliquidSymbolInfo(
            coin="BTC",
            asset_id=0,
            sz_decimals=3,
            tick_size=1.0,
            maker_fee_bps=1.44,
            taker_fee_bps=4.32,
        ),
        HyperliquidSymbolInfo(
            coin="xyz:BRENTOIL",
            asset_id=110030,
            sz_decimals=3,
            tick_size=0.001,
            maker_fee_bps=0.29,
            taker_fee_bps=0.86,
        ),
    ]
    manifest = build_run_manifest(
        record_root=tmp_path,
        testnet=False,
        duration=0.0,
        print_every_ms=30_000,
        health_every_ms=10_000,
        target_fills_per_symbol=100,
        max_record_root_mb=0.0,
        log_level="INFO",
        symbol_infos=infos,
    )

    assert manifest["mode"] == "paper"
    assert manifest["target_fills_per_symbol"] == 100
    assert manifest["symbols"][0]["record_dir"] == str(tmp_path / "BTC")
    assert manifest["symbols"][1]["record_dir"] == str(tmp_path / "xyz__BRENTOIL")


def test_hyperliquid_paper_defaults_cover_requested_watchlist() -> None:
    assert DEFAULT_PAPER_COINS == ("BTC", "ETH", "xyz:CL", "xyz:BRENTOIL")

