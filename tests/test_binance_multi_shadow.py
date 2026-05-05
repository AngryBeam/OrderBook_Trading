from pathlib import Path

from orderbook_trading.adapters.binance.rules import BinanceUsdmSymbolInfo
from orderbook_trading.apps.binance_multi_shadow import (
    DEFAULT_BACKGROUND_SYMBOLS,
    build_run_manifest,
    build_strategy_config,
    sanitize_symbol_for_path,
)


def test_sanitize_symbol_for_path_keeps_usdc_symbol() -> None:
    assert sanitize_symbol_for_path("ethusdc") == "ETHUSDC"


def test_build_strategy_config_uses_binance_symbol_metadata() -> None:
    info = BinanceUsdmSymbolInfo(
        symbol="ETHUSDC",
        base_asset="ETH",
        quote_asset="USDC",
        margin_asset="USDC",
        tick_size=0.1,
        step_size=0.0001,
        min_notional=5.0,
        price_precision=1,
        quantity_precision=4,
    )
    cfg = build_strategy_config(info, maker_fee_bps=0.0, taker_fee_bps=2.0)
    assert cfg.symbol == "ETHUSDC"
    assert cfg.tick_size == 0.1
    assert cfg.base_order_qty == 0.0001
    assert cfg.maker_fee_bps == 0.0
    assert cfg.taker_fee_bps == 2.0


def test_build_run_manifest_includes_binance_record_dirs(tmp_path: Path) -> None:
    infos = [
        BinanceUsdmSymbolInfo(
            symbol="BTCUSDC",
            base_asset="BTC",
            quote_asset="USDC",
            margin_asset="USDC",
            tick_size=0.1,
            step_size=0.001,
            min_notional=5.0,
            price_precision=1,
            quantity_precision=3,
        ),
    ]
    manifest = build_run_manifest(
        record_root=tmp_path,
        duration=0.0,
        depth_speed="100ms",
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        print_every_ms=30_000,
        health_every_ms=10_000,
        target_entries_per_symbol=100,
        max_record_root_mb=0.0,
        log_level="INFO",
        symbol_infos=infos,
    )
    assert manifest["venue"] == "binance_usdm"
    assert manifest["target_entries_per_symbol"] == 100
    assert manifest["symbols"][0]["record_dir"] == str(tmp_path / "BTCUSDC")


def test_default_background_symbols_cover_requested_active_usdc_pairs() -> None:
    assert DEFAULT_BACKGROUND_SYMBOLS == (
        "BTCUSDC",
        "ETHUSDC",
        "SOLUSDC",
        "BNBUSDC",
        "XRPUSDC",
        "LINKUSDC",
    )
