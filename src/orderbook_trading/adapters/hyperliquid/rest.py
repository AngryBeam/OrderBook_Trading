"""Thin Hyperliquid REST client for info endpoint calls."""

from __future__ import annotations

from typing import Any

import requests


MAINNET_API_URL = "https://api.hyperliquid.xyz"
TESTNET_API_URL = "https://api.hyperliquid-testnet.xyz"


class HyperliquidRestClient:
    """REST client for the Hyperliquid info endpoint."""

    def __init__(self, *, testnet: bool = False, timeout: float = 10.0):
        self.testnet = testnet
        self.base_url = TESTNET_API_URL if testnet else MAINNET_API_URL
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})

    def close(self) -> None:
        self._session.close()

    def _post(self, endpoint: str, payload: dict[str, Any]) -> Any:
        response = self._session.post(
            f"{self.base_url}{endpoint}",
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def get_meta(self) -> dict[str, Any]:
        return self._post("/info", {"type": "meta"})

    def get_meta_and_asset_ctxs(self) -> Any:
        return self._post("/info", {"type": "metaAndAssetCtxs"})

    def get_l2_book(self, coin: str) -> dict[str, Any]:
        return self._post("/info", {"type": "l2Book", "coin": coin})

    def get_recent_trades(self, coin: str) -> list[dict[str, Any]]:
        return self._post("/info", {"type": "recentTrades", "coin": coin})

    def get_all_mids(self) -> dict[str, str]:
        return self._post("/info", {"type": "allMids"})

    def get_user_state(self, user: str) -> dict[str, Any]:
        return self._post("/info", {"type": "clearinghouseState", "user": user})

