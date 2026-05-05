"""Event-driven orchestrator for the live V1 data-to-signal pipeline."""

from __future__ import annotations

import time
from dataclasses import dataclass

from orderbook_trading.core.local_order_book import LocalOrderBook
from orderbook_trading.core.rolling_store import RollingWindowStore
from orderbook_trading.core.trade_tape import TradeTape
from orderbook_trading.core.types import BookSnapshot, TradePrint
from orderbook_trading.features.feature_engine import FeatureEngine, FeatureSnapshot
from orderbook_trading.features.metrics import attribute_level_delta, compute_ofi_event
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.queue_estimator import QueueEstimator
from orderbook_trading.strategy.regime_classifier import RegimeClassifier
from orderbook_trading.strategy.signal_engine import SignalDecision, SignalEngine


@dataclass(frozen=True)
class StrategyEvaluation:
    feature_snapshot: FeatureSnapshot
    decision: SignalDecision


class StrategyEngine:
    """Live strategy pipeline from market events to signal decisions."""

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.book = LocalOrderBook(depth_cap=cfg.depth_cap)
        self.tape = TradeTape(maxlen=cfg.trade_tape_maxlen)
        self.rolling = RollingWindowStore(cfg.windows_ms)
        self.features = FeatureEngine(cfg)
        self.regimes = RegimeClassifier(cfg)
        self.signals = SignalEngine(cfg)
        self.queue = QueueEstimator(cfg)
        self._last_best_bid: float | None = None
        self._last_best_ask: float | None = None
        self._last_bid_qty_1: float | None = None
        self._last_ask_qty_1: float | None = None
        self._best_bid_first_seen_ts: int | None = None
        self._best_ask_first_seen_ts: int | None = None
        self._last_eval: StrategyEvaluation | None = None

    @property
    def last_evaluation(self) -> StrategyEvaluation | None:
        return self._last_eval

    def on_book_snapshot(self, snapshot: BookSnapshot) -> StrategyEvaluation:
        previous_best_bid = self.book.best_bid()
        previous_best_ask = self.book.best_ask()
        previous_bid_qty_1 = self.book.get_qty("BUY", previous_best_bid) if previous_best_bid is not None else 0.0
        previous_ask_qty_1 = self.book.get_qty("SELL", previous_best_ask) if previous_best_ask is not None else 0.0
        previous_top3_bid_qty = sum(level.qty for level in self.book.top_n_bids(3))
        previous_top3_ask_qty = sum(level.qty for level in self.book.top_n_asks(3))

        self.book.load_snapshot(
            snapshot.bids,
            snapshot.asks,
            snapshot.seq,
            exchange_ts=snapshot.exchange_ts,
            recv_ts=snapshot.recv_ts,
        )

        current_best_bid = self.book.best_bid()
        current_best_ask = self.book.best_ask()
        current_bid_qty_1 = self.book.get_qty("BUY", current_best_bid) if current_best_bid is not None else 0.0
        current_ask_qty_1 = self.book.get_qty("SELL", current_best_ask) if current_best_ask is not None else 0.0
        current_top3_bid_qty = sum(level.qty for level in self.book.top_n_bids(3))
        current_top3_ask_qty = sum(level.qty for level in self.book.top_n_asks(3))

        ofi_event = 0.0
        best_changed = 0
        if previous_best_bid is not None and previous_best_ask is not None and current_best_bid is not None and current_best_ask is not None:
            ofi_event = compute_ofi_event(
                previous_best_bid,
                previous_bid_qty_1,
                previous_best_ask,
                previous_ask_qty_1,
                current_best_bid,
                current_bid_qty_1,
                current_best_ask,
                current_ask_qty_1,
            )
            best_changed = int(current_best_bid != previous_best_bid or current_best_ask != previous_best_ask)

        recent_trade_window = self.tape.query_window(snapshot.exchange_ts, 100)
        traded_at_prev_bid = sum(trade.qty for trade in recent_trade_window if trade.price == previous_best_bid and trade.side == "SELL")
        traded_at_prev_ask = sum(trade.qty for trade in recent_trade_window if trade.price == previous_best_ask and trade.side == "BUY")
        bid_attr = attribute_level_delta(previous_bid_qty_1, current_bid_qty_1, traded_at_prev_bid)
        ask_attr = attribute_level_delta(previous_ask_qty_1, current_ask_qty_1, traded_at_prev_ask)

        bid_quote_life_ms = self._update_quote_life(side="BUY", price=current_best_bid, event_ts=snapshot.exchange_ts)
        ask_quote_life_ms = self._update_quote_life(side="SELL", price=current_best_ask, event_ts=snapshot.exchange_ts)
        short_lived_threshold_ms = 300.0

        book_speed = abs(current_top3_bid_qty - previous_top3_bid_qty) + abs(current_top3_ask_qty - previous_top3_ask_qty)

        payload = {
            "best_bid": current_best_bid,
            "best_ask": current_best_ask,
            "bid_qty_1": current_bid_qty_1,
            "ask_qty_1": current_ask_qty_1,
            "ofi_event": ofi_event,
            "best_changed": best_changed,
            "book_speed": book_speed,
            "add_vol_bid_1": bid_attr["add"],
            "add_vol_ask_1": ask_attr["add"],
            "cancel_vol_bid_1": bid_attr["cancel"],
            "cancel_vol_ask_1": ask_attr["cancel"],
            "fill_vol_bid_1": bid_attr["fill"],
            "fill_vol_ask_1": ask_attr["fill"],
            "short_lived_add_vol_bid_1": bid_attr["add"] if (bid_quote_life_ms or 0.0) < short_lived_threshold_ms else 0.0,
            "short_lived_add_vol_ask_1": ask_attr["add"] if (ask_quote_life_ms or 0.0) < short_lived_threshold_ms else 0.0,
            "short_lived_cancel_vol_bid_1": bid_attr["cancel"] if (bid_quote_life_ms or 0.0) < short_lived_threshold_ms else 0.0,
            "short_lived_cancel_vol_ask_1": ask_attr["cancel"] if (ask_quote_life_ms or 0.0) < short_lived_threshold_ms else 0.0,
            "quote_life_ms": max(bid_quote_life_ms or 0.0, ask_quote_life_ms or 0.0),
        }
        self.rolling.update_book_event(snapshot.exchange_ts, payload)
        return self.evaluate(snapshot.exchange_ts, recv_now_ts=snapshot.recv_ts)

    def on_trade(self, trade: TradePrint) -> StrategyEvaluation:
        self.tape.add(trade)
        self.rolling.update_trade_event(
            trade.exchange_ts,
            {"price": trade.price, "qty": trade.qty, "side": trade.side or "UNKNOWN"},
        )
        return self.evaluate(trade.exchange_ts, recv_now_ts=trade.recv_ts)

    def evaluate(self, now_ts: int | None = None, *, recv_now_ts: int | None = None) -> StrategyEvaluation:
        ts = now_ts if now_ts is not None else int(time.time() * 1_000)
        freshness_now_ts = recv_now_ts if self.cfg.use_recv_time_for_freshness else None
        feature_snapshot = self.features.compute(
            self.book,
            self.tape,
            self.rolling,
            ts,
            freshness_now_ts=freshness_now_ts,
        )

        queue_bid = self.queue.estimate_for_best_level(
            self.book,
            side="BUY",
            own_qty=self.cfg.base_order_qty,
            fill_rate_per_sec=feature_snapshot.fill_rate_bid_1 or 0.0,
            cancel_rate_per_sec=feature_snapshot.cancel_rate_bid_1 or 0.0,
        )
        queue_ask = self.queue.estimate_for_best_level(
            self.book,
            side="SELL",
            own_qty=self.cfg.base_order_qty,
            fill_rate_per_sec=feature_snapshot.fill_rate_ask_1 or 0.0,
            cancel_rate_per_sec=feature_snapshot.cancel_rate_ask_1 or 0.0,
        )
        feature_snapshot.queue_ahead_bid1 = queue_bid.queue_ahead
        feature_snapshot.fill_eta_bid1_ms = queue_bid.fill_eta_ms
        feature_snapshot.fill_prob_bid1_2s = queue_bid.fill_probability
        feature_snapshot.queue_ahead_ask1 = queue_ask.queue_ahead
        feature_snapshot.fill_eta_ask1_ms = queue_ask.fill_eta_ms
        feature_snapshot.fill_prob_ask1_2s = queue_ask.fill_probability

        if feature_snapshot.latency_ms is not None and feature_snapshot.latency_ms > self.cfg.stale_after_ms:
            feature_snapshot.stale = True

        feature_snapshot.regime = self.regimes.classify(feature_snapshot)
        decision = self.signals.decide(feature_snapshot)
        evaluation = StrategyEvaluation(feature_snapshot=feature_snapshot, decision=decision)
        self._last_eval = evaluation
        return evaluation

    def _update_quote_life(self, *, side: str, price: float | None, event_ts: int) -> float | None:
        if side == "BUY":
            if price is None:
                self._best_bid_first_seen_ts = None
                self._last_best_bid = None
                return None
            if self._last_best_bid != price or self._best_bid_first_seen_ts is None:
                self._last_best_bid = price
                self._best_bid_first_seen_ts = event_ts
                return 0.0
            return float(event_ts - self._best_bid_first_seen_ts)

        if price is None:
            self._best_ask_first_seen_ts = None
            self._last_best_ask = None
            return None
        if self._last_best_ask != price or self._best_ask_first_seen_ts is None:
            self._last_best_ask = price
            self._best_ask_first_seen_ts = event_ts
            return 0.0
        return float(event_ts - self._best_ask_first_seen_ts)
