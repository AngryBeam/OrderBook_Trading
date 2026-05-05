from orderbook_trading.adapters.binance.normalizer import BinanceUsdmNormalizer


def test_binance_normalizer_maps_agg_trade_side_from_market_maker_flag() -> None:
    normalizer = BinanceUsdmNormalizer("ETHUSDC")
    buy_trade = normalizer.normalize_agg_trade({"p": "2274.2", "q": "1.5", "T": 123, "m": False})
    sell_trade = normalizer.normalize_agg_trade({"p": "2274.1", "q": "2.0", "T": 124, "m": True})
    assert buy_trade is not None and buy_trade.side == "BUY"
    assert sell_trade is not None and sell_trade.side == "SELL"


def test_binance_normalizer_builds_book_delta_from_depth_update() -> None:
    normalizer = BinanceUsdmNormalizer("ETHUSDC")
    delta = normalizer.normalize_book_delta(
        {
            "E": 123456789,
            "T": 123456788,
            "U": 157,
            "u": 160,
            "pu": 149,
            "b": [["2274.2", "10"]],
            "a": [["2274.3", "12"]],
        }
    )
    assert delta.symbol == "ETHUSDC"
    assert delta.seq_start == 157
    assert delta.seq_end == 160
    assert delta.bids == [(2274.2, 10.0)]
    assert delta.asks == [(2274.3, 12.0)]
