"""Queue and fill timing models."""

from __future__ import annotations

from dataclasses import dataclass

from orderbook_trading.core.local_order_book import LocalOrderBook
from orderbook_trading.core.types import Side
from orderbook_trading.features.metrics import (
    estimate_fill_eta_ms,
    estimate_fill_probability,
    estimate_queue_ahead_fifo,
)
from orderbook_trading.settings import StrategyConfig


@dataclass(frozen=True)
class QueueEstimate:
    queue_ahead: float
    fill_eta_ms: float
    fill_probability: float


class QueueEstimator:
    """Simple FIFO queue estimator for passive decision support."""

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg

    def estimate_for_best_level(
        self,
        book: LocalOrderBook,
        *,
        side: Side,
        own_qty: float,
        fill_rate_per_sec: float,
        cancel_rate_per_sec: float,
        horizon_ms: int | None = None,
    ) -> QueueEstimate:
        price = book.best_bid() if side == "BUY" else book.best_ask()
        if price is None:
            return QueueEstimate(queue_ahead=float("inf"), fill_eta_ms=float("inf"), fill_probability=0.0)
        visible_qty = book.get_qty(side, price)
        queue_ahead = estimate_queue_ahead_fifo(visible_qty_at_level=visible_qty)
        effective_rate = max(0.0, fill_rate_per_sec + self.cfg.queue_cancel_credit * cancel_rate_per_sec)
        eta_ms = estimate_fill_eta_ms(queue_ahead, own_qty, effective_rate)
        probability = estimate_fill_probability(horizon_ms or self.cfg.queue_fill_horizon_ms, eta_ms)
        return QueueEstimate(queue_ahead=queue_ahead, fill_eta_ms=eta_ms, fill_probability=probability)

