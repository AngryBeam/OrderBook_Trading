"""Authenticated Binance USD-M execution wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import requests

from orderbook_trading.config import BinanceCredentials

from .rest import BinanceUsdmRestClient
from .rules import BinanceUsdmSymbolInfo, load_usdm_symbol_info


@dataclass(frozen=True)
class BinanceOrderResult:
    success: bool
    oid: int | None = None
    status: str | None = None
    filled_qty: float = 0.0
    avg_price: float | None = None
    error: str | None = None
    raw_response: dict[str, Any] | None = None


@dataclass(frozen=True)
class BinanceCancelResult:
    success: bool
    oid: int | None = None
    error: str | None = None
    raw_response: dict[str, Any] | None = None


class BinanceUsdmExecutionClient:
    """Thin wrapper for authenticated Binance USD-M execution."""

    def __init__(self, credentials: BinanceCredentials):
        self.credentials = credentials
        self.rest = BinanceUsdmRestClient(
            testnet=credentials.testnet,
            api_key=credentials.api_key,
            api_secret=credentials.api_secret,
        )
        self._symbol_info_cache: dict[str, BinanceUsdmSymbolInfo] = {}
        self._hedge_mode: bool | None = None

    def close(self) -> None:
        self.rest.close()

    def get_open_orders(self, symbol: str) -> list[dict[str, Any]]:
        return self.rest.get_open_orders(symbol)

    def get_position_risk(self, symbol: str) -> list[dict[str, Any]]:
        return self.rest.get_position_risk(symbol)

    def _symbol_info(self, symbol: str) -> BinanceUsdmSymbolInfo:
        normalized_symbol = symbol.upper()
        if normalized_symbol not in self._symbol_info_cache:
            self._symbol_info_cache[normalized_symbol] = load_usdm_symbol_info(self.rest, normalized_symbol)
        return self._symbol_info_cache[normalized_symbol]

    def _is_hedge_mode(self) -> bool:
        if self._hedge_mode is None:
            self._hedge_mode = self.rest.get_position_mode()
        return self._hedge_mode

    def place_limit_order(
        self,
        *,
        coin: str,
        is_buy: bool,
        size: float,
        price: float,
        tif: str = "Gtc",
        reduce_only: bool = False,
    ) -> BinanceOrderResult:
        try:
            symbol_info = self._symbol_info(coin)
            hedge_mode = self._is_hedge_mode()
            response = self.rest.place_limit_order(
                symbol=coin,
                side="BUY" if is_buy else "SELL",
                quantity=_quantize_to_step(size, step=symbol_info.step_size),
                price=_quantize_to_step(price, step=symbol_info.tick_size),
                time_in_force=self._map_tif(tif),
                reduce_only=None if hedge_mode else reduce_only,
                position_side=_position_side(is_buy=is_buy, reduce_only=reduce_only) if hedge_mode else None,
            )
        except requests.HTTPError as exc:
            return BinanceOrderResult(success=False, error=_extract_http_error(exc))

        status = str(response.get("status") or "NEW").upper()
        avg_price = float(response.get("avgPrice", 0.0) or 0.0) or None
        return BinanceOrderResult(
            success=True,
            oid=int(response["orderId"]) if response.get("orderId") is not None else None,
            status=status,
            filled_qty=float(response.get("executedQty", 0.0) or 0.0),
            avg_price=avg_price,
            raw_response=response,
        )

    def cancel_order(self, *, coin: str, oid: int) -> BinanceCancelResult:
        try:
            response = self.rest.cancel_order(symbol=coin, order_id=oid)
        except requests.HTTPError as exc:
            return BinanceCancelResult(success=False, oid=oid, error=_extract_http_error(exc))

        return BinanceCancelResult(
            success=True,
            oid=int(response["orderId"]) if response.get("orderId") is not None else oid,
            raw_response=response,
        )

    @staticmethod
    def _map_tif(tif: str) -> str:
        normalized = tif.strip().upper()
        mapping = {
            "ALO": "GTX",
            "GTX": "GTX",
            "IOC": "IOC",
            "FOK": "FOK",
            "GTC": "GTC",
        }
        return mapping.get(normalized, "GTC")


def _extract_http_error(exc: requests.HTTPError) -> str:
    response = exc.response
    if response is None:
        return str(exc)
    try:
        payload = response.json()
    except ValueError:
        return response.text or str(exc)
    if isinstance(payload, dict):
        message = payload.get("msg") or payload.get("message") or payload.get("code")
        if message is not None:
            return str(message)
    return str(payload)


def _quantize_to_step(value: float, *, step: float) -> str:
    decimal_value = Decimal(str(value))
    decimal_step = Decimal(str(step))
    if decimal_step <= 0:
        return format(decimal_value, "f")
    quantized = (decimal_value / decimal_step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * decimal_step
    text = format(quantized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _position_side(*, is_buy: bool, reduce_only: bool) -> str:
    if reduce_only:
        return "SHORT" if is_buy else "LONG"
    return "LONG" if is_buy else "SHORT"
