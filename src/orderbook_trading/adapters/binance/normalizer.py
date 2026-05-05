"""Normalize Binance USD-M REST and WebSocket payloads to local core models."""

from __future__ import annotations

import time

from orderbook_trading.core.types import BookDelta, BookSnapshot, TradePrint


class BinanceUsdmNormalizer:
    """Convert Binance USD-M public payloads into project-native dataclasses."""

    def __init__(self, symbol: str):
        self.symbol = symbol.upper()

    def normalize_book_snapshot(self, payload: dict) -> BookSnapshot:
        recv_ts = int(time.time() * 1_000)
        mono_ts = time.monotonic_ns()
        exchange_ts = int(payload.get("E") or payload.get("T") or recv_ts)
        return BookSnapshot(
            symbol=self.symbol,
            bids=self._normalize_levels(payload.get("bids", [])),
            asks=self._normalize_levels(payload.get("asks", [])),
            seq=int(payload.get("lastUpdateId") or 0),
            exchange_ts=exchange_ts,
            recv_ts=recv_ts,
            mono_ts=mono_ts,
        )

    def normalize_book_delta(self, payload: dict) -> BookDelta:
        recv_ts = int(time.time() * 1_000)
        mono_ts = time.monotonic_ns()
        exchange_ts = int(payload.get("E") or payload.get("T") or recv_ts)
        return BookDelta(
            symbol=self.symbol,
            bids=self._normalize_levels(payload.get("b", [])),
            asks=self._normalize_levels(payload.get("a", [])),
            seq_start=int(payload.get("U") or 0),
            seq_end=int(payload.get("u") or 0),
            checksum=None,
            exchange_ts=exchange_ts,
            recv_ts=recv_ts,
            mono_ts=mono_ts,
        )

    def normalize_agg_trade(self, payload: dict) -> TradePrint | None:
        price = payload.get("p")
        qty = payload.get("q")
        trade_ts = payload.get("T")
        if price is None or qty is None or trade_ts is None:
            return None
        recv_ts = int(time.time() * 1_000)
        mono_ts = time.monotonic_ns()
        buyer_is_maker = bool(payload.get("m"))
        side = "SELL" if buyer_is_maker else "BUY"
        return TradePrint(
            symbol=self.symbol,
            price=float(price),
            qty=float(qty),
            side=side,
            exchange_ts=int(trade_ts),
            recv_ts=recv_ts,
            mono_ts=mono_ts,
        )

    @staticmethod
    def _normalize_levels(levels: list[list[str] | tuple[str, str]]) -> list[tuple[float, float]]:
        normalized: list[tuple[float, float]] = []
        for level in levels:
            if not isinstance(level, (list, tuple)) or len(level) < 2:
                continue
            normalized.append((float(level[0]), float(level[1])))
        return normalized
