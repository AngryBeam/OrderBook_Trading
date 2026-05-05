"""Binance USD-M market-data gateway with local book management."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from orderbook_trading.core.local_order_book import LocalOrderBook
from orderbook_trading.core.types import BookSnapshot, TradePrint

from .normalizer import BinanceUsdmNormalizer
from .public_ws import BinanceUsdmPublicWebSocketClient
from .rest import BinanceUsdmRestClient


class BinanceUsdmGateway:
    """Bootstrap from REST depth snapshot and keep a local book from diff-depth events."""

    def __init__(
        self,
        *,
        symbol: str,
        testnet: bool = False,
        depth_speed: str = "100ms",
        depth_cap: int = 100,
        snapshot_limit: int = 100,
        resync_backoff_seconds: float = 2.0,
        on_book_snapshot: Callable[[BookSnapshot], None] | None = None,
        on_trade: Callable[[TradePrint], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.symbol = symbol.upper()
        self.testnet = testnet
        self.depth_speed = depth_speed
        self.snapshot_limit = snapshot_limit
        self.resync_backoff_seconds = resync_backoff_seconds
        self.book = LocalOrderBook(depth_cap=depth_cap)
        self.rest = BinanceUsdmRestClient(testnet=testnet)
        self.normalizer = BinanceUsdmNormalizer(self.symbol)
        self.on_book_snapshot = on_book_snapshot
        self.on_trade = on_trade
        self.on_error = on_error
        self.ws = BinanceUsdmPublicWebSocketClient(
            testnet=testnet,
            on_depth=self._handle_depth,
            on_trade=self._handle_trade,
            on_error=on_error,
        )
        self._initialized = False
        self._resync_in_flight = False
        self._buffered_depth_events: list[dict] = []
        self._last_stream_u: int | None = None
        self._running = False

    async def start(self, *, include_trades: bool = True) -> None:
        self._running = True
        await self.ws.subscribe_symbol(self.symbol, include_trades=include_trades, depth_speed=self.depth_speed)
        await self.ws.start()
        await self._bootstrap_from_rest()

    async def stop(self) -> None:
        self._running = False
        await self.ws.stop()
        self.rest.close()

    async def _bootstrap_from_rest(self) -> None:
        payload = await asyncio.to_thread(self.rest.get_depth, self.symbol, limit=self.snapshot_limit)
        snapshot = self.normalizer.normalize_book_snapshot(payload)
        self.book.load_snapshot(
            snapshot.bids,
            snapshot.asks,
            snapshot.seq,
            exchange_ts=snapshot.exchange_ts,
            recv_ts=snapshot.recv_ts,
        )
        self._initialized = True
        self._last_stream_u = None
        if self.on_book_snapshot is not None:
            self.on_book_snapshot(snapshot)

        buffered = list(self._buffered_depth_events)
        self._buffered_depth_events.clear()
        for event in buffered:
            self._process_depth_event(event)

    def _handle_depth(self, _: str, payload: dict) -> None:
        if not self._initialized:
            self._buffered_depth_events.append(payload)
            return
        self._process_depth_event(payload)

    def _handle_trade(self, _: str, payload: dict) -> None:
        if self.on_trade is None:
            return
        trade = self.normalizer.normalize_agg_trade(payload)
        if trade is not None:
            self.on_trade(trade)

    def _process_depth_event(self, payload: dict) -> None:
        current_seq = self.book.last_seq
        if current_seq is None:
            self._request_resync()
            return

        event_u = int(payload.get("u") or 0)
        event_U = int(payload.get("U") or 0)
        event_pu = int(payload.get("pu") or 0)
        if event_u < current_seq:
            return

        if self._last_stream_u is None:
            if not (event_U <= current_seq <= event_u):
                self._request_resync()
                return
        elif event_pu != self._last_stream_u:
            self._request_resync()
            return

        delta = self.normalizer.normalize_book_delta(payload)
        if not self.book.apply_delta(delta):
            self._request_resync()
            return

        self._last_stream_u = event_u
        if self.on_book_snapshot is not None:
            self.on_book_snapshot(
                BookSnapshot(
                    symbol=self.symbol,
                    bids=[(level.price, level.qty) for level in self.book.top_n_bids(self.book.depth_cap)],
                    asks=[(level.price, level.qty) for level in self.book.top_n_asks(self.book.depth_cap)],
                    seq=self.book.last_seq or delta.seq_end,
                    exchange_ts=delta.exchange_ts,
                    recv_ts=delta.recv_ts,
                    mono_ts=delta.mono_ts,
                )
            )

    def _request_resync(self) -> None:
        if self._resync_in_flight:
            return
        self._initialized = False
        self._last_stream_u = None
        self._resync_in_flight = True

        async def _resync() -> None:
            try:
                while self._running:
                    try:
                        await asyncio.sleep(self.resync_backoff_seconds)
                        await self._bootstrap_from_rest()
                        return
                    except Exception as exc:
                        if self.on_error is not None:
                            self.on_error(exc)
            finally:
                self._resync_in_flight = False

        asyncio.get_running_loop().create_task(_resync())
