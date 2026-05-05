"""Basic risk checks from the V1 blueprint."""

from __future__ import annotations

from orderbook_trading.execution.models import Position
from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.settings import StrategyConfig


class RiskManager:
    """Basic entry and halt controls."""

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.daily_loss = 0.0
        self.kill_switch = False

    def can_enter(self, feat: FeatureSnapshot, position: Position) -> bool:
        if self.kill_switch or feat.stale:
            return False
        if feat.spread_ticks is not None and feat.spread_ticks > self.cfg.max_spread_ticks:
            return False
        if abs(position.qty) >= self.cfg.max_position_qty:
            return False
        return True

    def compute_order_qty(self, feat: FeatureSnapshot, position: Position) -> float:
        available = max(0.0, self.cfg.max_position_qty - abs(position.qty))
        qty = min(self.cfg.base_order_qty, available)
        if feat.bid_qty_1 is not None and feat.ask_qty_1 is not None:
            qty = min(qty, 0.1 * min(feat.bid_qty_1, feat.ask_qty_1))
        return max(0.0, qty)

    def should_hard_stop(self, feat: FeatureSnapshot, position: Position) -> bool:
        if self.kill_switch:
            return True
        if feat.score_long is not None and feat.score_long <= self.cfg.urgent_exit_score and position.qty > 0:
            return True
        if feat.score_short is not None and feat.score_short <= self.cfg.urgent_exit_score and position.qty < 0:
            return True
        return False

    def should_halt(self, feat: FeatureSnapshot) -> bool:
        return self.kill_switch or feat.stale

    def should_take_profit(self, feat: FeatureSnapshot, position: Position) -> bool:
        if position.qty > 0 and feat.best_ask is not None and position.avg_price > 0:
            return (feat.best_ask - position.avg_price) / max(self.cfg.tick_size, 1e-12) >= self.cfg.take_profit_ticks
        if position.qty < 0 and feat.best_bid is not None and position.avg_price > 0:
            return (position.avg_price - feat.best_bid) / max(self.cfg.tick_size, 1e-12) >= self.cfg.take_profit_ticks
        return False

    def record_realized_pnl(self, pnl_delta: float) -> None:
        self.daily_loss += pnl_delta
        if self.daily_loss <= -abs(self.cfg.max_daily_loss):
            self.kill_switch = True
