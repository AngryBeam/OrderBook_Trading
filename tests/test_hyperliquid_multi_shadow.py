import argparse
from pathlib import Path

from orderbook_trading.adapters.hyperliquid.rules import HyperliquidSymbolInfo
from orderbook_trading.apps.hyperliquid_multi_shadow import (
    DEFAULT_BACKGROUND_COINS,
    build_run_manifest,
    build_strategy_config,
    sanitize_coin_for_path,
)


def test_sanitize_coin_for_path_handles_hip3_symbol() -> None:
    assert sanitize_coin_for_path("xyz:SP500") == "xyz__SP500"


def test_build_strategy_config_uses_symbol_metadata() -> None:
    info = HyperliquidSymbolInfo(
        coin="xyz:CL",
        asset_id=110029,
        sz_decimals=3,
        tick_size=0.001,
        maker_fee_bps=0.29,
        taker_fee_bps=0.29,
    )
    cfg = build_strategy_config(info)
    assert cfg.symbol == "xyz:CL"
    assert cfg.tick_size == 0.001
    assert cfg.base_order_qty == 0.001
    assert cfg.maker_fee_bps == 0.29
    assert cfg.taker_fee_bps == 0.29


def test_build_run_manifest_includes_record_dirs(tmp_path: Path) -> None:
    infos = [
        HyperliquidSymbolInfo(
            coin="HYPE",
            asset_id=1,
            sz_decimals=2,
            tick_size=0.01,
            maker_fee_bps=1.44,
            taker_fee_bps=1.44,
        ),
        HyperliquidSymbolInfo(
            coin="xyz:SP500",
            asset_id=120001,
            sz_decimals=2,
            tick_size=0.01,
            maker_fee_bps=0.29,
            taker_fee_bps=0.29,
        ),
    ]
    manifest = build_run_manifest(
        record_root=tmp_path,
        testnet=False,
        duration=0.0,
        print_every_ms=30_000,
        health_every_ms=10_000,
        target_entries_per_symbol=100,
        max_record_root_mb=0.0,
        log_level="INFO",
        symbol_infos=infos,
    )
    assert manifest["record_root"] == str(tmp_path)
    assert manifest["target_entries_per_symbol"] == 100
    assert manifest["symbols"][0]["record_dir"] == str(tmp_path / "HYPE")
    assert manifest["symbols"][1]["record_dir"] == str(tmp_path / "xyz__SP500")


def test_default_background_coins_cover_requested_watchlist() -> None:
    assert DEFAULT_BACKGROUND_COINS == (
        "xyz:CL",
        "HYPE",
        "ETH",
        "xyz:BRENTOIL",
        "SOL",
        "xyz:SP500",
    )
