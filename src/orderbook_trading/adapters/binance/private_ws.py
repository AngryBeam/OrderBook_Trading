"""Authenticated Binance USD-M user data WebSocket client."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from typing import Any

import websockets

from .rest import BinanceUsdmRestClient


MAINNET_PRIVATE_WS_BASE_URL = "wss://fstream.binance.com"
TESTNET_PRIVATE_WS_BASE_URL = "wss://fstream.binancefuture.com"


class BinanceUsdmPrivateWebSocketClient:
    def __init__(
        self,
        *,
        rest_client: BinanceUsdmRestClient,
        testnet: bool = False,
        on_order_update: Callable[[dict[str, Any]], None] | None = None,
        on_account_update: Callable[[dict[str, Any]], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.rest_client = rest_client
        self.testnet = testnet
        self.on_order_update = on_order_update
        self.on_account_update = on_account_update
        self.on_error = on_error

        self._listen_key: str | None = None
        self._ws: Any = None
        self._running = False
        self._message_task: asyncio.Task | None = None
        self._keepalive_task: asyncio.Task | None = None

    async def start(self) -> None:
        self._running = True
        self._listen_key = await asyncio.to_thread(self.rest_client.start_user_stream)
        await self._connect()
        self._message_task = asyncio.create_task(self._message_loop())
        self._keepalive_task = asyncio.create_task(self._keepalive_loop())

    async def stop(self) -> None:
        self._running = False
        for task in (self._message_task, self._keepalive_task):
            if task is not None:
                task.cancel()
        for task in (self._message_task, self._keepalive_task):
            if task is not None:
                await asyncio.gather(task, return_exceptions=True)
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
        if self._listen_key is not None:
            try:
                await asyncio.to_thread(self.rest_client.close_user_stream)
            except Exception as exc:
                if self.on_error is not None:
                    self.on_error(exc)
            self._listen_key = None

    async def _connect(self) -> None:
        if not self._listen_key:
            raise ValueError("listenKey is required before connecting Binance private stream")
        ws_base_url = TESTNET_PRIVATE_WS_BASE_URL if self.testnet else MAINNET_PRIVATE_WS_BASE_URL
        self._ws = await websockets.connect(f"{ws_base_url}/ws/{self._listen_key}")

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
                    await self._connect()

    async def _keepalive_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(30 * 60)
                await asyncio.to_thread(self.rest_client.keepalive_user_stream)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if self.on_error is not None:
                    self.on_error(exc)

    def _handle_message(self, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        event_type = payload.get("e")
        if event_type == "ORDER_TRADE_UPDATE" and self.on_order_update is not None:
            order = payload.get("o")
            if isinstance(order, dict):
                self.on_order_update(order)
        elif event_type == "ACCOUNT_UPDATE" and self.on_account_update is not None:
            self.on_account_update(payload)
