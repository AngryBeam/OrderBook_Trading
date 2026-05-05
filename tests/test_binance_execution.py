from dataclasses import dataclass

import requests

from orderbook_trading.adapters.binance.execution import BinanceUsdmExecutionClient, _extract_http_error, _quantize_to_step
from orderbook_trading.adapters.binance.rules import BinanceUsdmSymbolInfo
from orderbook_trading.config import BinanceCredentials


@dataclass
class _FakeRest:
    last_place: dict | None = None
    last_cancel: dict | None = None
    hedge_mode: bool = False

    def place_limit_order(self, **kwargs):
        self.last_place = kwargs
        return {"orderId": 123, "status": "NEW", "executedQty": "0", "avgPrice": "0"}

    def cancel_order(self, **kwargs):
        self.last_cancel = kwargs
        return {"orderId": 123, "status": "CANCELED"}

    def get_position_mode(self):
        return self.hedge_mode


def test_binance_execution_client_maps_post_only_to_gtx() -> None:
    client = BinanceUsdmExecutionClient(BinanceCredentials(api_key="key", api_secret="secret", testnet=True))
    fake_rest = _FakeRest()
    client.rest = fake_rest  # type: ignore[assignment]
    client._symbol_info_cache["ETHUSDC"] = BinanceUsdmSymbolInfo(  # noqa: SLF001
        symbol="ETHUSDC",
        base_asset="ETH",
        quote_asset="USDC",
        margin_asset="USDC",
        tick_size=0.01,
        step_size=0.001,
        min_notional=20.0,
        price_precision=2,
        quantity_precision=3,
    )

    result = client.place_limit_order(coin="ETHUSDC", is_buy=True, size=0.01, price=100.0, tif="Alo", reduce_only=False)

    assert result.success is True
    assert fake_rest.last_place["time_in_force"] == "GTX"


def test_binance_execution_client_sets_position_side_in_hedge_mode() -> None:
    client = BinanceUsdmExecutionClient(BinanceCredentials(api_key="key", api_secret="secret", testnet=True))
    fake_rest = _FakeRest(hedge_mode=True)
    client.rest = fake_rest  # type: ignore[assignment]
    client._symbol_info_cache["ETHUSDC"] = BinanceUsdmSymbolInfo(  # noqa: SLF001
        symbol="ETHUSDC",
        base_asset="ETH",
        quote_asset="USDC",
        margin_asset="USDC",
        tick_size=0.01,
        step_size=0.001,
        min_notional=20.0,
        price_precision=2,
        quantity_precision=3,
    )

    client.place_limit_order(coin="ETHUSDC", is_buy=False, size=0.01, price=100.0, tif="Gtc", reduce_only=True)

    assert fake_rest.last_place["position_side"] == "LONG"
    assert fake_rest.last_place["reduce_only"] is None


def test_extract_http_error_reads_binance_message() -> None:
    response = requests.Response()
    response.status_code = 400
    response._content = b'{"code":-2010,"msg":"ReduceOnly Order is rejected."}'  # noqa: SLF001
    error = requests.HTTPError(response=response)

    assert _extract_http_error(error) == "ReduceOnly Order is rejected."


def test_quantize_to_step_rounds_short_float_repr() -> None:
    assert _quantize_to_step(2313.5199999999999818, step=0.01) == "2313.52"
    assert _quantize_to_step(0.009000000000000001, step=0.001) == "0.009"
