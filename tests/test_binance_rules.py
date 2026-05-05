from orderbook_trading.adapters.binance.rules import load_usdm_symbol_info


class _FakeRestClient:
    def get_exchange_info(self) -> dict:
        return {
            "symbols": [
                {
                    "symbol": "ETHUSDC",
                    "baseAsset": "ETH",
                    "quoteAsset": "USDC",
                    "marginAsset": "USDC",
                    "pricePrecision": 1,
                    "quantityPrecision": 4,
                    "filters": [
                        {"filterType": "PRICE_FILTER", "tickSize": "0.1"},
                        {"filterType": "LOT_SIZE", "stepSize": "0.0001"},
                        {"filterType": "MIN_NOTIONAL", "notional": "5"},
                    ],
                }
            ]
        }


def test_load_usdm_symbol_info_uses_filter_tick_and_step_size() -> None:
    info = load_usdm_symbol_info(_FakeRestClient(), "ethusdc")
    assert info.symbol == "ETHUSDC"
    assert info.base_asset == "ETH"
    assert info.quote_asset == "USDC"
    assert info.margin_asset == "USDC"
    assert info.tick_size == 0.1
    assert info.step_size == 0.0001
    assert info.min_notional == 5.0
