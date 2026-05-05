"""Normalize Hyperliquid REST and WebSocket payloads to local core models."""

from __future__ import annotations

import time

from orderbook_trading.core.types import BookSnapshot, TradePrint


class HyperliquidNormalizer:
    """Converter from Hyperliquid payloads to project-native dataclasses."""

    def __init__(self, symbol: str):
        self.symbol = symbol

    def normalize_book_snapshot(self, payload: dict) -> BookSnapshot:
        ts = int(payload.get("time", int(time.time() * 1_000)))
        recv_ts = int(time.time() * 1_000)
        mono_ts = time.monotonic_ns()
        levels = payload.get("levels", [[], []])
        bids = self._normalize_levels(levels[0] if len(levels) > 0 else [])
        asks = self._normalize_levels(levels[1] if len(levels) > 1 else [])
        return BookSnapshot(
            symbol=self.symbol,
            bids=bids,
            asks=asks,
            seq=ts,
            exchange_ts=ts,
            recv_ts=recv_ts,
            mono_ts=mono_ts,
        )

    def normalize_trades(self, payload: list[dict]) -> list[TradePrint]:
        recv_ts = int(time.time() * 1_000)
        mono_ts = time.monotonic_ns()
        trades: list[TradePrint] = []
        for trade in payload:
            px = trade.get("px")
            sz = trade.get("sz")
            trade_ts = trade.get("time")
            if px is None or sz is None or trade_ts is None:
                continue
            side = "BUY" if str(trade.get("side", "")).upper() == "B" else "SELL"
            trades.append(
                TradePrint(
                    symbol=self.symbol,
                    price=float(px),
                    qty=float(sz),
                    side=side,
                    exchange_ts=int(trade_ts),
                    recv_ts=recv_ts,
                    mono_ts=mono_ts,
                )
            )
        return trades

    @staticmethod
    def _normalize_levels(levels: list[dict]) -> list[tuple[float, float]]:
        normalized: list[tuple[float, float]] = []
        for level in levels:
            px = level.get("px") if isinstance(level, dict) else None
            sz = level.get("sz") if isinstance(level, dict) else None
            if px is None or sz is None:
                continue
            normalized.append((float(px), float(sz)))
        return normalized
