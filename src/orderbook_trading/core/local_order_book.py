"""Generic local order book for Phase 1 market-data work."""

from __future__ import annotations

from dataclasses import dataclass, field

from .types import BookDelta, BookLevel, Side


@dataclass
class LocalOrderBook:
    """A minimal MBP local order book with snapshot and delta support."""

    depth_cap: int = 25
    bids: dict[float, float] = field(default_factory=dict)
    asks: dict[float, float] = field(default_factory=dict)
    last_seq: int | None = None
    is_stale: bool = False
    last_exchange_ts: int | None = None
    last_recv_ts: int | None = None

    def load_snapshot(
        self,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
        seq: int,
        *,
        exchange_ts: int | None = None,
        recv_ts: int | None = None,
    ) -> None:
        self.bids = {}
        self.asks = {}
        self._apply_side(self.bids, bids)
        self._apply_side(self.asks, asks)
        self._trim_to_cap()
        self.last_seq = seq
        self.last_exchange_ts = exchange_ts
        self.last_recv_ts = recv_ts
        self.is_stale = self.is_crossed()

    def apply_delta(self, delta: BookDelta) -> bool:
        if self.last_seq is None:
            self.is_stale = True
            return False

        if delta.seq_start > self.last_seq + 1 or delta.seq_end < self.last_seq:
            self.is_stale = True
            return False

        self._apply_side(self.bids, delta.bids)
        self._apply_side(self.asks, delta.asks)
        self._trim_to_cap()
        self.last_seq = delta.seq_end
        self.last_exchange_ts = delta.exchange_ts
        self.last_recv_ts = delta.recv_ts
        self.is_stale = self.is_crossed()
        return not self.is_stale

    def best_bid(self) -> float | None:
        if not self.bids:
            return None
        return max(self.bids)

    def best_ask(self) -> float | None:
        if not self.asks:
            return None
        return min(self.asks)

    def top_n_bids(self, n: int) -> list[BookLevel]:
        prices = sorted(self.bids, reverse=True)[:n]
        return [BookLevel(price=price, qty=self.bids[price]) for price in prices]

    def top_n_asks(self, n: int) -> list[BookLevel]:
        prices = sorted(self.asks)[:n]
        return [BookLevel(price=price, qty=self.asks[price]) for price in prices]

    def get_qty(self, side: Side, price: float) -> float:
        levels = self.bids if side == "BUY" else self.asks
        return float(levels.get(price, 0.0))

    def mid_price(self) -> float | None:
        bid = self.best_bid()
        ask = self.best_ask()
        if bid is None or ask is None:
            return None
        return (bid + ask) / 2.0

    def spread(self) -> float | None:
        bid = self.best_bid()
        ask = self.best_ask()
        if bid is None or ask is None:
            return None
        return ask - bid

    def spread_ticks(self, tick_size: float) -> float | None:
        spread = self.spread()
        if spread is None or tick_size <= 0:
            return None
        return spread / tick_size

    def is_crossed(self) -> bool:
        bid = self.best_bid()
        ask = self.best_ask()
        if bid is None or ask is None:
            return False
        return bid >= ask

    def _apply_side(self, side_levels: dict[float, float], updates: list[tuple[float, float]]) -> None:
        for price, qty in updates:
            if qty <= 0:
                side_levels.pop(price, None)
            else:
                side_levels[price] = qty

    def _trim_to_cap(self) -> None:
        if len(self.bids) > self.depth_cap:
            keep = set(sorted(self.bids, reverse=True)[: self.depth_cap])
            self.bids = {price: qty for price, qty in self.bids.items() if price in keep}
        if len(self.asks) > self.depth_cap:
            keep = set(sorted(self.asks)[: self.depth_cap])
            self.asks = {price: qty for price, qty in self.asks.items() if price in keep}

