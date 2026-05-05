"""Rolling event store for book and trade aggregates."""

from __future__ import annotations

from collections import deque
from typing import Any


class RollingWindowStore:
    """Event-backed rolling store for fast feature aggregation."""

    def __init__(self, windows_ms: list[int]):
        self.windows_ms = sorted(windows_ms)
        self.max_window_ms = self.windows_ms[-1] if self.windows_ms else 0
        self.book_events: deque[tuple[int, dict[str, Any]]] = deque()
        self.trade_events: deque[tuple[int, dict[str, Any]]] = deque()

    def update_book_event(self, event_ts: int, payload: dict[str, Any]) -> None:
        self.book_events.append((event_ts, dict(payload)))
        self._prune(now_ts=event_ts)

    def update_trade_event(self, event_ts: int, payload: dict[str, Any]) -> None:
        self.trade_events.append((event_ts, dict(payload)))
        self._prune(now_ts=event_ts)

    def get(self, window_ms: int, now_ts: int | None = None) -> dict[str, Any]:
        if not self.windows_ms:
            return {}

        now_value = now_ts if now_ts is not None else self._latest_ts()
        threshold = now_value - window_ms
        book_events = [(ts, payload) for ts, payload in self.book_events if ts >= threshold]
        trade_events = [(ts, payload) for ts, payload in self.trade_events if ts >= threshold]

        book_aggregate = self._aggregate_book_events(book_events, now_value)
        trade_aggregate = self._aggregate_trade_events(trade_events)
        return {
            **book_aggregate,
            **trade_aggregate,
            "book_event_count": len(book_events),
            "trade_event_count": len(trade_events),
            "window_ms": window_ms,
        }

    def _latest_ts(self) -> int:
        latest = 0
        if self.book_events:
            latest = max(latest, self.book_events[-1][0])
        if self.trade_events:
            latest = max(latest, self.trade_events[-1][0])
        return latest

    def _prune(self, *, now_ts: int) -> None:
        if self.max_window_ms <= 0:
            return
        threshold = now_ts - self.max_window_ms
        while self.book_events and self.book_events[0][0] < threshold:
            self.book_events.popleft()
        while self.trade_events and self.trade_events[0][0] < threshold:
            self.trade_events.popleft()

    @staticmethod
    def _aggregate_book_events(book_events: list[tuple[int, dict[str, Any]]], now_ts: int) -> dict[str, Any]:
        aggregates = {
            "ofi": 0.0,
            "book_speed": 0.0,
            "best_change_count": 0,
            "first_best_bid": None,
            "first_best_ask": None,
            "last_best_bid": None,
            "last_best_ask": None,
            "add_vol_bid_1": 0.0,
            "add_vol_ask_1": 0.0,
            "cancel_vol_bid_1": 0.0,
            "cancel_vol_ask_1": 0.0,
            "fill_vol_bid_1": 0.0,
            "fill_vol_ask_1": 0.0,
            "short_lived_add_vol_bid_1": 0.0,
            "short_lived_add_vol_ask_1": 0.0,
            "short_lived_cancel_vol_bid_1": 0.0,
            "short_lived_cancel_vol_ask_1": 0.0,
            "exposure_bid_1": 0.0,
            "exposure_ask_1": 0.0,
            "last_bid_qty_1": 0.0,
            "last_ask_qty_1": 0.0,
            "quote_life_ms_sum": 0.0,
            "quote_life_samples": 0,
        }
        if not book_events:
            return aggregates

        for index, (event_ts, payload) in enumerate(book_events):
            next_ts = book_events[index + 1][0] if index + 1 < len(book_events) else now_ts
            dt_ms = max(0, next_ts - event_ts)
            bid_qty = RollingWindowStore._safe_float(payload.get("bid_qty_1"), 0.0)
            ask_qty = RollingWindowStore._safe_float(payload.get("ask_qty_1"), 0.0)
            best_bid = payload.get("best_bid")
            best_ask = payload.get("best_ask")
            if aggregates["first_best_bid"] is None:
                aggregates["first_best_bid"] = best_bid
            if aggregates["first_best_ask"] is None:
                aggregates["first_best_ask"] = best_ask
            aggregates["last_best_bid"] = best_bid
            aggregates["last_best_ask"] = best_ask
            aggregates["exposure_bid_1"] += (dt_ms / 1_000.0) * bid_qty
            aggregates["exposure_ask_1"] += (dt_ms / 1_000.0) * ask_qty
            aggregates["last_bid_qty_1"] = bid_qty
            aggregates["last_ask_qty_1"] = ask_qty
            aggregates["ofi"] += RollingWindowStore._safe_float(payload.get("ofi_event"), 0.0)
            aggregates["book_speed"] += RollingWindowStore._safe_float(payload.get("book_speed"), 0.0)
            aggregates["best_change_count"] += int(payload.get("best_changed", 0))
            aggregates["add_vol_bid_1"] += RollingWindowStore._safe_float(payload.get("add_vol_bid_1"), 0.0)
            aggregates["add_vol_ask_1"] += RollingWindowStore._safe_float(payload.get("add_vol_ask_1"), 0.0)
            aggregates["cancel_vol_bid_1"] += RollingWindowStore._safe_float(payload.get("cancel_vol_bid_1"), 0.0)
            aggregates["cancel_vol_ask_1"] += RollingWindowStore._safe_float(payload.get("cancel_vol_ask_1"), 0.0)
            aggregates["fill_vol_bid_1"] += RollingWindowStore._safe_float(payload.get("fill_vol_bid_1"), 0.0)
            aggregates["fill_vol_ask_1"] += RollingWindowStore._safe_float(payload.get("fill_vol_ask_1"), 0.0)
            aggregates["short_lived_add_vol_bid_1"] += RollingWindowStore._safe_float(payload.get("short_lived_add_vol_bid_1"), 0.0)
            aggregates["short_lived_add_vol_ask_1"] += RollingWindowStore._safe_float(payload.get("short_lived_add_vol_ask_1"), 0.0)
            aggregates["short_lived_cancel_vol_bid_1"] += RollingWindowStore._safe_float(payload.get("short_lived_cancel_vol_bid_1"), 0.0)
            aggregates["short_lived_cancel_vol_ask_1"] += RollingWindowStore._safe_float(payload.get("short_lived_cancel_vol_ask_1"), 0.0)
            if "quote_life_ms" in payload:
                aggregates["quote_life_ms_sum"] += RollingWindowStore._safe_float(payload["quote_life_ms"], 0.0)
                aggregates["quote_life_samples"] += 1
        return aggregates

    @staticmethod
    def _aggregate_trade_events(trade_events: list[tuple[int, dict[str, Any]]]) -> dict[str, Any]:
        buy_aggr_vol = 0.0
        sell_aggr_vol = 0.0
        vp: dict[float, float] = {}
        for _, payload in trade_events:
            qty = RollingWindowStore._safe_float(payload.get("qty"), 0.0)
            price = RollingWindowStore._safe_float(payload.get("price"), 0.0)
            side = str(payload.get("side", "UNKNOWN")).upper()
            if side == "BUY":
                buy_aggr_vol += qty
            elif side == "SELL":
                sell_aggr_vol += qty
            vp[price] = vp.get(price, 0.0) + qty
        return {
            "buy_aggr_vol": buy_aggr_vol,
            "sell_aggr_vol": sell_aggr_vol,
            "cvd": buy_aggr_vol - sell_aggr_vol,
            "vp": vp,
        }

    @staticmethod
    def _safe_float(value: Any, default: float = 0.0) -> float:
        if value is None:
            return default
        return float(value)
