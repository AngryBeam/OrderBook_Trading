from orderbook_trading.adapters.hyperliquid.rules import normalize_limit_price, quantize_size


def test_quantize_size_uses_sz_decimals() -> None:
    assert quantize_size(0.00249, 3) == 0.002
    assert quantize_size(1.23456, 2) == 1.23


def test_normalize_limit_price_matches_hyperliquid_style() -> None:
    price = normalize_limit_price(84567.123456, sz_decimals=3, is_spot=False)
    assert isinstance(price, float)
    assert round(price, 3) == price
