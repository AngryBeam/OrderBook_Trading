"""Generic rolling trade tape."""

from __future__ import annotations

from collections import deque

from .types import TradePrint


class TradeTape:
    """Rolling store for normalized trades."""

    def __init__(self, maxlen: int = 100_000):
        self.trades: deque[TradePrint] = deque(maxlen=maxlen)

    def add(self, trade: TradePrint) -> None:
        self.trades.append(trade)

    def query_window(self, now_ts: int, window_ms: int) -> list[TradePrint]:
        threshold = now_ts - window_ms
        return [trade for trade in self.trades if trade.exchange_ts >= threshold]

    def volume_by_side(self, now_ts: int, window_ms: int) -> dict[str, float]:
        totals = {"BUY": 0.0, "SELL": 0.0, "UNKNOWN": 0.0}
        for trade in self.query_window(now_ts, window_ms):
            if trade.side is None:
                totals["UNKNOWN"] += trade.qty
            else:
                totals[trade.side] += trade.qty
        return totals

