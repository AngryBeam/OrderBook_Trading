"""Binance USD-M Futures REST client for public and authenticated endpoints."""

from __future__ import annotations

import hashlib
import hmac
import time
from decimal import Decimal
from urllib.parse import urlencode
from typing import Any

import requests


MAINNET_API_URL = "https://fapi.binance.com"
TESTNET_API_URL = "https://demo-fapi.binance.com"


class BinanceUsdmRestClient:
    """REST client for Binance USD-M Futures public and signed endpoints."""

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        testnet: bool = False,
        api_key: str | None = None,
        api_secret: str | None = None,
    ):
        self.base_url = TESTNET_API_URL if testnet else MAINNET_API_URL
        self.testnet = testnet
        self.timeout = timeout
        self.api_key = api_key
        self.api_secret = api_secret
        self._session = requests.Session()

    def close(self) -> None:
        self._session.close()

    def _request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        *,
        signed: bool = False,
        api_key_only: bool = False,
    ) -> Any:
        payload = dict(params or {})
        headers: dict[str, str] = {}
        if signed:
            if not self.api_key or not self.api_secret:
                raise ValueError("Signed Binance request requires api_key and api_secret")
            payload.setdefault("timestamp", int(time.time() * 1_000))
            query = urlencode(payload, doseq=True)
            payload["signature"] = hmac.new(
                self.api_secret.encode("utf-8"),
                query.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            headers["X-MBX-APIKEY"] = self.api_key
        elif api_key_only:
            if not self.api_key:
                raise ValueError("Binance request requires api_key")
            headers["X-MBX-APIKEY"] = self.api_key

        response = self._session.request(
            method=method.upper(),
            url=f"{self.base_url}{endpoint}",
            params=payload if method.upper() == "GET" else None,
            data=payload if method.upper() in {"POST", "PUT", "DELETE"} else None,
            headers=headers,
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def get_exchange_info(self) -> dict[str, Any]:
        return self._request("GET", "/fapi/v1/exchangeInfo")

    def get_depth(self, symbol: str, *, limit: int = 1000) -> dict[str, Any]:
        return self._request("GET", "/fapi/v1/depth", {"symbol": symbol.upper(), "limit": limit})

    def get_open_orders(self, symbol: str) -> list[dict[str, Any]]:
        payload = self._request("GET", "/fapi/v1/openOrders", {"symbol": symbol.upper()}, signed=True)
        return payload if isinstance(payload, list) else []

    def get_position_risk(self, symbol: str) -> list[dict[str, Any]]:
        payload = self._request("GET", "/fapi/v2/positionRisk", {"symbol": symbol.upper()}, signed=True)
        return payload if isinstance(payload, list) else []

    def get_position_mode(self) -> bool:
        payload = self._request("GET", "/fapi/v1/positionSide/dual", signed=True)
        if isinstance(payload, dict):
            return bool(payload.get("dualSidePosition"))
        return False

    def start_user_stream(self) -> str:
        payload = self._request("POST", "/fapi/v1/listenKey", api_key_only=True)
        listen_key = payload.get("listenKey") if isinstance(payload, dict) else None
        if not listen_key:
            raise ValueError("Binance user stream did not return listenKey")
        return str(listen_key)

    def keepalive_user_stream(self) -> str:
        payload = self._request("PUT", "/fapi/v1/listenKey", api_key_only=True)
        listen_key = payload.get("listenKey") if isinstance(payload, dict) else None
        if not listen_key:
            raise ValueError("Binance keepalive did not return listenKey")
        return str(listen_key)

    def close_user_stream(self) -> None:
        self._request("DELETE", "/fapi/v1/listenKey", api_key_only=True)

    def place_limit_order(
        self,
        *,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        time_in_force: str,
        reduce_only: bool | None = False,
        position_side: str | None = None,
        new_client_order_id: str | None = None,
        new_order_resp_type: str = "ACK",
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "symbol": symbol.upper(),
            "side": side.upper(),
            "type": "LIMIT",
            "timeInForce": time_in_force,
            "quantity": _format_decimal(quantity),
            "price": _format_decimal(price),
            "newOrderRespType": new_order_resp_type,
        }
        if reduce_only is not None:
            params["reduceOnly"] = "true" if reduce_only else "false"
        if position_side:
            params["positionSide"] = position_side
        if new_client_order_id:
            params["newClientOrderId"] = new_client_order_id
        payload = self._request("POST", "/fapi/v1/order", params, signed=True)
        return payload if isinstance(payload, dict) else {}

    def cancel_order(
        self,
        *,
        symbol: str,
        order_id: int | None = None,
        orig_client_order_id: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"symbol": symbol.upper()}
        if order_id is not None:
            params["orderId"] = int(order_id)
        if orig_client_order_id is not None:
            params["origClientOrderId"] = orig_client_order_id
        payload = self._request("DELETE", "/fapi/v1/order", params, signed=True)
        return payload if isinstance(payload, dict) else {}


def _format_decimal(value: float) -> str:
    text = format(Decimal(str(value)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text
