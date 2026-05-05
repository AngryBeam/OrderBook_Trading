"""Public Binance USD-M Futures WebSocket client for depth and aggregate trades."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable

import websockets


MAINNET_WS_BASE_URL = "wss://fstream.binance.com"
TESTNET_WS_BASE_URL = "wss://fstream.binancefuture.com"


class BinanceUsdmPublicWebSocketClient:
    """Combined-stream WebSocket client with reconnect and callbacks."""

    def __init__(
        self,
        *,
        testnet: bool = False,
        on_depth: Callable[[str, dict[str, Any]], None] | None = None,
        on_trade: Callable[[str, dict[str, Any]], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.testnet = testnet
        self.on_depth = on_depth
        self.on_trade = on_trade
        self.on_error = on_error

        self._ws: Any = None
        self._running = False
        self._streams: list[str] = []
        self._task: asyncio.Task | None = None
        self._last_message_ts = 0.0

    async def subscribe_symbol(self, symbol: str, *, include_trades: bool = True, depth_speed: str = "100ms") -> None:
        symbol_lc = symbol.lower()
        depth_stream = f"{symbol_lc}@depth@{depth_speed}" if depth_speed else f"{symbol_lc}@depth"
        self._streams.append(depth_stream)
        if include_trades:
            self._streams.append(f"{symbol_lc}@aggTrade")

    async def start(self) -> None:
        if not self._streams:
            raise ValueError("No Binance streams configured before start()")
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
        streams = "/".join(self._streams)
        ws_base_url = TESTNET_WS_BASE_URL if self.testnet else MAINNET_WS_BASE_URL
        self._ws = await websockets.connect(f"{ws_base_url}/stream?streams={streams}")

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
        if not isinstance(data, dict):
            return
        payload = data.get("data", data)
        if not isinstance(payload, dict):
            return
        event_type = payload.get("e")
        symbol = str(payload.get("s", "")).upper()
        if not symbol:
            return
        if event_type == "depthUpdate" and self.on_depth is not None:
            self.on_depth(symbol, payload)
        elif event_type == "aggTrade" and self.on_trade is not None:
            self.on_trade(symbol, payload)

    def message_age_ms(self) -> float:
        if self._last_message_ts <= 0:
            return float("inf")
        return max(0.0, (time.time() - self._last_message_ts) * 1000.0)
