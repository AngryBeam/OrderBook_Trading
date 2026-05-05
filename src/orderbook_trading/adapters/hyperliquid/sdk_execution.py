"""Authenticated Hyperliquid execution wrapper backed by the official SDK."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests
from eth_account import Account as EthAccount
from hyperliquid.exchange import Exchange
from hyperliquid.info import Info
from hyperliquid.utils import constants as hl_constants

from orderbook_trading.config import HyperliquidCredentials


@dataclass(frozen=True)
class HyperliquidOrderResult:
    success: bool
    oid: int | None = None
    status: str | None = None
    filled_qty: float = 0.0
    avg_price: float | None = None
    error: str | None = None
    raw_response: dict[str, Any] | None = None


@dataclass(frozen=True)
class HyperliquidCancelResult:
    success: bool
    oid: int | None = None
    error: str | None = None
    raw_response: dict[str, Any] | None = None


class HyperliquidSdkExecutionClient:
    """Thin wrapper for authenticated Hyperliquid execution."""

    def __init__(self, credentials: HyperliquidCredentials):
        self.credentials = credentials
        self.base_url = hl_constants.TESTNET_API_URL if credentials.testnet else hl_constants.MAINNET_API_URL
        self._info: Info | None = None
        self._exchange: Exchange | None = None

    @property
    def info(self) -> Info:
        if self._info is None:
            meta = requests.post(
                f"{self.base_url}/info",
                json={"type": "meta"},
                timeout=10,
            ).json()
            self._info = Info(base_url=self.base_url, skip_ws=True, meta=meta)
        return self._info

    @property
    def exchange(self) -> Exchange:
        if self._exchange is None:
            wallet = EthAccount.from_key(self.credentials.private_key)
            self._exchange = Exchange(
                wallet=wallet,
                base_url=self.base_url,
                account_address=self.credentials.account_address,
            )
        return self._exchange

    def get_user_state(self) -> dict[str, Any]:
        return self.info.user_state(self.credentials.account_address)

    def get_open_orders(self) -> list[dict[str, Any]]:
        return self.info.open_orders(self.credentials.account_address)

    def get_l2_book(self, coin: str) -> dict[str, Any]:
        return self.info.l2_snapshot(coin)

    def place_limit_order(
        self,
        *,
        coin: str,
        is_buy: bool,
        size: float,
        price: float,
        tif: str = "Alo",
        reduce_only: bool = False,
    ) -> HyperliquidOrderResult:
        response = self.exchange.order(
            coin,
            is_buy,
            size,
            price,
            {"limit": {"tif": tif}},
            reduce_only=reduce_only,
        )
        return self._parse_order_response(response)

    def cancel_order(self, *, coin: str, oid: int) -> HyperliquidCancelResult:
        response = self.exchange.cancel(coin, oid)
        if response and response.get("status") == "ok":
            return HyperliquidCancelResult(success=True, oid=oid, raw_response=response)
        return HyperliquidCancelResult(
            success=False,
            oid=oid,
            error=self._extract_error(response),
            raw_response=response,
        )

    @staticmethod
    def _parse_order_response(response: dict[str, Any] | None) -> HyperliquidOrderResult:
        if response and response.get("status") == "ok":
            statuses = response.get("response", {}).get("data", {}).get("statuses", [])
            if statuses:
                first = statuses[0]
                if "resting" in first:
                    return HyperliquidOrderResult(
                        success=True,
                        oid=int(first["resting"]["oid"]),
                        status="RESTING",
                        raw_response=response,
                    )
                if "filled" in first:
                    filled = first["filled"]
                    return HyperliquidOrderResult(
                        success=True,
                        oid=int(filled["oid"]),
                        status="FILLED",
                        filled_qty=float(filled.get("totalSz", filled.get("sz", 0.0)) or 0.0),
                        avg_price=float(filled.get("avgPx", 0.0) or 0.0) or None,
                        raw_response=response,
                    )
                if "error" in first:
                    return HyperliquidOrderResult(
                        success=False,
                        error=str(first["error"]),
                        raw_response=response,
                    )
        return HyperliquidOrderResult(
            success=False,
            error=HyperliquidSdkExecutionClient._extract_error(response),
            raw_response=response,
        )

    @staticmethod
    def _extract_error(response: dict[str, Any] | None) -> str:
        if response is None:
            return "no_response"
        if "error" in response:
            return str(response["error"])
        statuses = response.get("response", {}).get("data", {}).get("statuses", [])
        if statuses and "error" in statuses[0]:
            return str(statuses[0]["error"])
        return "unknown_error"
