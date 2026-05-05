"""Hyperliquid market-data gateway using the local normalizer and WebSocket clients."""

from __future__ import annotations

from collections.abc import Callable

from orderbook_trading.adapters.hyperliquid.normalizer import HyperliquidNormalizer
from orderbook_trading.adapters.hyperliquid.public_ws import HyperliquidPublicWebSocketClient
from orderbook_trading.adapters.hyperliquid.rest import HyperliquidRestClient
from orderbook_trading.core.types import BookSnapshot, TradePrint


class HyperliquidGateway:
    """Load an initial snapshot then stream live book and trades."""

    def __init__(
        self,
        *,
        symbol: str,
        testnet: bool = False,
        on_book_snapshot: Callable[[BookSnapshot], None] | None = None,
        on_trade: Callable[[TradePrint], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.symbol = symbol
        self.rest = HyperliquidRestClient(testnet=testnet)
        self.normalizer = HyperliquidNormalizer(symbol)
        self.on_book_snapshot = on_book_snapshot
        self.on_trade = on_trade
        self.ws = HyperliquidPublicWebSocketClient(
            testnet=testnet,
            on_book=self._handle_book,
            on_trades=self._handle_trades,
            on_error=on_error,
        )

    def load_rest_snapshot(self) -> BookSnapshot:
        payload = self.rest.get_l2_book(self.symbol)
        snapshot = self.normalizer.normalize_book_snapshot(payload)
        if self.on_book_snapshot is not None:
            self.on_book_snapshot(snapshot)
        return snapshot

    async def start(self, *, include_trades: bool = True) -> None:
        self.load_rest_snapshot()
        await self.ws.subscribe_coin(self.symbol, include_trades=include_trades)
        await self.ws.start()

    async def stop(self) -> None:
        await self.ws.stop()
        self.rest.close()

    def _handle_book(self, _: str, payload: dict) -> None:
        if self.on_book_snapshot is None:
            return
        self.on_book_snapshot(self.normalizer.normalize_book_snapshot(payload))

    def _handle_trades(self, _: str, payload: list[dict]) -> None:
        if self.on_trade is None:
            return
        for trade in self.normalizer.normalize_trades(payload):
            self.on_trade(trade)

