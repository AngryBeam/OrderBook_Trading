"""Private Hyperliquid WebSocket client for open orders, fills, and account state."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable

import websockets


MAINNET_WS_URL = "wss://api.hyperliquid.xyz/ws"
TESTNET_WS_URL = "wss://api.hyperliquid-testnet.xyz/ws"


class HyperliquidPrivateWebSocketClient:
    """User-stream client keyed by wallet/account address subscriptions."""

    def __init__(
        self,
        *,
        wallet_address: str,
        testnet: bool = False,
        on_open_orders: Callable[[list[dict[str, Any]]], None] | None = None,
        on_fills: Callable[[list[dict[str, Any]]], None] | None = None,
        on_clearinghouse_state: Callable[[dict[str, Any]], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.wallet_address = wallet_address
        self.ws_url = TESTNET_WS_URL if testnet else MAINNET_WS_URL
        self.on_open_orders = on_open_orders
        self.on_fills = on_fills
        self.on_clearinghouse_state = on_clearinghouse_state
        self.on_error = on_error

        self._ws: Any = None
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._running = True
        self._ws = await websockets.connect(self.ws_url)
        await self._subscribe_defaults()
        self._task = asyncio.create_task(self._message_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._ws is not None:
            await self._ws.close()
            self._ws = None

    async def _subscribe_defaults(self) -> None:
        assert self._ws is not None
        for subscription in (
            {"type": "openOrders", "user": self.wallet_address},
            {"type": "clearinghouseState", "user": self.wallet_address},
            {"type": "userFills", "user": self.wallet_address},
        ):
            await self._ws.send(json.dumps({"method": "subscribe", "subscription": subscription}))

    async def _message_loop(self) -> None:
        while self._running:
            try:
                if self._ws is None:
                    await asyncio.sleep(0.1)
                    continue
                payload = await self._ws.recv()
                self._handle_message(json.loads(payload))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if self.on_error is not None:
                    self.on_error(exc)
                if self._running:
                    await asyncio.sleep(1.0)
                    self._ws = await websockets.connect(self.ws_url)
                    await self._subscribe_defaults()

    def _handle_message(self, data: Any) -> None:
        if not isinstance(data, dict):
            return

        channel = data.get("channel")
        if channel == "openOrders" and self.on_open_orders is not None:
            orders = list(data.get("data", {}).get("orders", []) or [])
            self.on_open_orders([order for order in orders if isinstance(order, dict)])
        elif channel == "userFills" and self.on_fills is not None:
            fills = list(data.get("data", {}).get("fills", []) or [])
            self.on_fills([fill for fill in fills if isinstance(fill, dict)])
        elif channel == "clearinghouseState" and self.on_clearinghouse_state is not None:
            self.on_clearinghouse_state(dict(data.get("data", {}) or {}))

