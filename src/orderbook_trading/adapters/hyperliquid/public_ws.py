"""Public Hyperliquid WebSocket client for L2 book and trades."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable

import websockets


MAINNET_WS_URL = "wss://api.hyperliquid.xyz/ws"
TESTNET_WS_URL = "wss://api.hyperliquid-testnet.xyz/ws"


class HyperliquidPublicWebSocketClient:
    """Small public WebSocket client with reconnect and callbacks."""

    def __init__(
        self,
        *,
        testnet: bool = False,
        on_book: Callable[[str, dict[str, Any]], None] | None = None,
        on_trades: Callable[[str, list[dict[str, Any]]], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.ws_url = TESTNET_WS_URL if testnet else MAINNET_WS_URL
        self.on_book = on_book
        self.on_trades = on_trades
        self.on_error = on_error

        self._ws: Any = None
        self._running = False
        self._subscriptions: list[dict[str, Any]] = []
        self._task: asyncio.Task | None = None
        self._last_message_ts = 0.0

    async def add_subscription(self, subscription: dict[str, Any]) -> None:
        self._subscriptions.append(subscription)
        if self._ws is not None:
            await self._ws.send(json.dumps({"method": "subscribe", "subscription": subscription}))

    async def subscribe_coin(self, coin: str, *, include_trades: bool = True) -> None:
        await self.add_subscription({"type": "l2Book", "coin": coin})
        if include_trades:
            await self.add_subscription({"type": "trades", "coin": coin})

    async def start(self) -> None:
        self._running = True
        await self._connect()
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

    async def _connect(self) -> None:
        self._ws = await websockets.connect(self.ws_url)
        for subscription in self._subscriptions:
            await self._ws.send(json.dumps({"method": "subscribe", "subscription": subscription}))

    async def _message_loop(self) -> None:
        while self._running:
            try:
                if self._ws is None:
                    await asyncio.sleep(0.1)
                    continue

                payload = await self._ws.recv()
                data = json.loads(payload)
                self._last_message_ts = time.time()
                self._handle_message(data)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if self.on_error is not None:
                    self.on_error(exc)
                if self._running:
                    await asyncio.sleep(1.0)
                    await self._connect()

    def _handle_message(self, data: Any) -> None:
        if isinstance(data, list):
            for item in data:
                self._handle_message(item)
            return
        if not isinstance(data, dict):
            return

        channel = data.get("channel")
        if channel == "l2Book" and self.on_book is not None:
            book = data.get("data", {})
            coin = str(book.get("coin", "") or "")
            if coin:
                self.on_book(coin, book)
        elif channel == "trades" and self.on_trades is not None:
            raw = data.get("data", [])
            if isinstance(raw, dict):
                trades = list(raw.get("trades", []))
            else:
                trades = list(raw)
            coin = str(trades[0].get("coin", "") or "") if trades else ""
            if coin:
                self.on_trades(coin, [trade for trade in trades if isinstance(trade, dict)])

    def message_age_ms(self) -> float:
        if self._last_message_ts <= 0:
            return float("inf")
        return max(0.0, (time.time() - self._last_message_ts) * 1000.0)

