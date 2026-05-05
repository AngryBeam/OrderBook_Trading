from orderbook_trading.adapters.hyperliquid.normalizer import HyperliquidNormalizer


def test_normalizer_skips_invalid_trades() -> None:
    normalizer = HyperliquidNormalizer("BTC")
    trades = normalizer.normalize_trades(
        [
            {"px": "100.0", "sz": "0.1", "side": "B", "time": 1_000},
            {"px": None, "sz": "0.2", "side": "A", "time": 1_001},
            {"px": "101.0", "sz": None, "side": "A", "time": 1_002},
        ]
    )
    assert len(trades) == 1
    assert trades[0].price == 100.0
    assert trades[0].qty == 0.1
    assert trades[0].side == "BUY"

