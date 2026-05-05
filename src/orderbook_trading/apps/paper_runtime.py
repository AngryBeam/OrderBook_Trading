"""Shared paper-trading runtime for live market-data lifecycle validation."""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass

from orderbook_trading.apps.paper_monitoring import PaperSymbolRuntimeStats
from orderbook_trading.execution.execution_manager import ExecutionManager
from orderbook_trading.execution.models import WorkingOrder
from orderbook_trading.execution.order_state_machine import derive_strategy_state
from orderbook_trading.execution.paper import PaperExecutionClient
from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.risk.risk_manager import RiskManager
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.strategy_engine import StrategyEngine


logger = logging.getLogger(__name__)


ENTRY_ACTIONS = {"LONG_PASSIVE", "LONG_AGGRESSIVE", "SHORT_PASSIVE", "SHORT_AGGRESSIVE"}
EXIT_ACTIONS = {"URGENT_EXIT_LONG", "URGENT_EXIT_SHORT"}


@dataclass(frozen=True)
class PaperOrderMeta:
    registered_ts: int
    fill_eta_ms: float | None
    fill_probability: float
    fill_draw: float


@dataclass(frozen=True)
class PaperOpenTrade:
    entry_ts: int
    entry_side: str
    entry_price: float
    qty: float
    entry_fee: float
    entry_post_only: bool
    entry_action: str
    entry_client_order_id: str


class PaperTrader:
    """Drive OMS, simulated fills, and PnL from live market data."""

    def __init__(
        self,
        *,
        symbol: str,
        cfg: StrategyConfig,
        engine: StrategyEngine,
        risk: RiskManager,
        execution: ExecutionManager,
        adapter: PaperExecutionClient,
        recorder: Recorder | None,
        stats: PaperSymbolRuntimeStats,
        print_every_ms: int,
    ):
        self.symbol = symbol
        self.cfg = cfg
        self.engine = engine
        self.risk = risk
        self.execution = execution
        self.adapter = adapter
        self.recorder = recorder
        self.stats = stats
        self.print_every_ms = print_every_ms
        self.last_print_ts = 0
        self._paper_order_meta: dict[str, PaperOrderMeta] = {}
        self._open_trade: PaperOpenTrade | None = None
        self._position_no_trade_since_ts: int | None = None
        self._position_illiquid_since_ts: int | None = None

    def on_book_snapshot(self, snapshot: object) -> None:
        self.stats.record_book_event()
        if self.recorder is not None:
            self.recorder.log_market_event("book_snapshot", snapshot)
        self.engine.on_book_snapshot(snapshot)
        self._after_market_event()

    def on_trade(self, trade: object) -> None:
        self.stats.record_trade_event()
        if self.recorder is not None:
            self.recorder.log_market_event("trade", trade)
        self.engine.on_trade(trade)
        self._after_market_event()

    def _after_market_event(self) -> None:
        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return
        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        self.stats.record_evaluation(
            ts=feat.ts,
            action=decision.action,
            regime=decision.regime,
            stale=feat.stale,
        )
        if self.recorder is not None:
            self.recorder.log_feature_snapshot(feat)
            self.recorder.log_decision(decision)
        self._drive_orders()
        self._simulate_fills()
        self._mark_to_market()
        self._maybe_log_status()

    def _drive_orders(self) -> None:
        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return

        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        position = self.execution.position
        entry_order = self.execution.get_working_entry()
        exit_order = self.execution.get_working_exit()
        state = derive_strategy_state(
            position_qty=position.qty,
            has_working_entry=entry_order is not None,
            has_working_exit=exit_order is not None,
            halted=self.risk.should_halt(feat),
        )

        if state == "HALTED":
            if entry_order is not None:
                self.execution.cancel(entry_order.client_order_id)
                self.stats.record_cancel()
                self._record_order("cancel_entry_halt", entry_order)
                self._paper_order_meta.pop(entry_order.client_order_id, None)
            if abs(position.qty) > 0 and exit_order is None:
                self._place_urgent_exit()
            return

        if state == "FLAT":
            if decision.action not in ENTRY_ACTIONS or not self.risk.can_enter(feat, position):
                return
            qty = self.risk.compute_order_qty(feat, position)
            if qty <= 0:
                return
            side = "BUY" if decision.action.startswith("LONG") else "SELL"
            post_only = decision.action.endswith("PASSIVE")
            price = self._entry_price(side=side, post_only=post_only, feat=feat)
            if price is None:
                return
            client_order_id = self.execution.place_entry(
                side=side,
                price=price,
                qty=qty,
                post_only=post_only,
                tag=decision.action,
            )
            order = self.execution.working_orders[client_order_id]
            self._register_paper_order(order, feat)
            self._record_order("entry_submitted", order)
            return

        if state == "WORKING_ENTRY" and entry_order is not None:
            invalid_reason = self._entry_invalid_reason(entry_order)
            if invalid_reason is not None:
                self.execution.cancel(entry_order.client_order_id)
                self.stats.record_cancel()
                self._record_order("entry_canceled", entry_order, cancel_reason=invalid_reason)
                self._paper_order_meta.pop(entry_order.client_order_id, None)
                return
            desired_price = self._entry_price(side=entry_order.side, post_only=entry_order.is_post_only, feat=feat)
            if self._can_reprice(entry_order, desired_price):
                old_client_order_id = entry_order.client_order_id
                new_client_order_id = self.execution.replace(entry_order.client_order_id, desired_price)
                if new_client_order_id is not None:
                    self.stats.record_cancel()
                    self._paper_order_meta.pop(old_client_order_id, None)
                    new_order = self.execution.working_orders[new_client_order_id]
                    self._register_paper_order(new_order, feat)
                    self._record_order("entry_repriced", new_order)
            return

        if state in {"LONG_ACTIVE", "SHORT_ACTIVE"}:
            lifecycle_exit_reason = self._lifecycle_exit_reason(feat)
            urgent_exit = (
                lifecycle_exit_reason is not None
                or decision.action in EXIT_ACTIONS
                or self.risk.should_hard_stop(feat, position)
            )
            take_profit = self.risk.should_take_profit(feat, position)
            if urgent_exit:
                if exit_order is None or exit_order.is_post_only or self._exit_price(post_only=False, feat=feat) != exit_order.price:
                    self._place_or_replace_exit(
                        post_only=False,
                        existing=exit_order,
                        tag=f"EXIT:{lifecycle_exit_reason}" if lifecycle_exit_reason is not None else "EXIT",
                    )
                return
            if take_profit and exit_order is None:
                self._place_or_replace_exit(post_only=True, existing=exit_order, tag="EXIT:take_profit")
            return

        if state == "WORKING_EXIT" and exit_order is not None and abs(position.qty) > 0:
            lifecycle_exit_reason = self._lifecycle_exit_reason(feat)
            urgent_exit = (
                lifecycle_exit_reason is not None
                or decision.action in EXIT_ACTIONS
                or self.risk.should_hard_stop(feat, position)
            )
            desired_price = self._exit_price(post_only=not urgent_exit, feat=feat)
            if self._can_reprice(exit_order, desired_price):
                old_client_order_id = exit_order.client_order_id
                new_client_order_id = self.execution.replace(exit_order.client_order_id, desired_price)
                if new_client_order_id is not None:
                    self.stats.record_cancel()
                    self._paper_order_meta.pop(old_client_order_id, None)
                    new_order = self.execution.working_orders[new_client_order_id]
                    self._register_paper_order(new_order, feat)
                    self._record_order("exit_repriced", new_order)

    def _entry_invalid_reason(self, order: WorkingOrder) -> str | None:
        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return None
        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        now_ms = int(time.time() * 1_000)
        order_age_ms = now_ms - order.submit_ts
        score = decision.score_long if order.side == "BUY" else decision.score_short
        queue_eta = feat.fill_eta_bid1_ms if order.side == "BUY" else feat.fill_eta_ask1_ms
        regime = feat.regime or decision.regime or "UNKNOWN"

        if feat.stale or regime == "STALE":
            return "regime_stale"
        if regime == "TOXIC":
            return "regime_toxic"
        if order_age_ms > self.cfg.max_order_age_ms:
            return "max_order_age"

        if order.is_post_only and self.cfg.hold_passive_entries_until_toxic:
            return None

        if decision.action == "NO_TRADE":
            return "decision_no_trade"
        if regime == "ILLIQUID":
            return "regime_illiquid"
        if score < self.cfg.cancel_score:
            return "score_below_cancel"
        if queue_eta is not None and queue_eta > self.cfg.max_entry_eta_ms:
            return "queue_eta_too_slow"
        return None

    def _lifecycle_exit_reason(self, feat: FeatureSnapshot) -> str | None:
        open_trade = self._open_trade
        position = self.execution.position
        if open_trade is None or position.qty == 0:
            self._position_no_trade_since_ts = None
            self._position_illiquid_since_ts = None
            return None

        evaluation = self.engine.last_evaluation
        decision = evaluation.decision if evaluation is not None else None
        regime = feat.regime or (decision.regime if decision is not None else None) or "UNKNOWN"

        if self.cfg.exit_on_toxic_regime and regime == "TOXIC":
            return "regime_toxic"
        if self.cfg.max_position_holding_ms > 0 and feat.ts - open_trade.entry_ts >= self.cfg.max_position_holding_ms:
            return "max_holding_time"
        if self.cfg.exit_adverse_ticks > 0 and self._adverse_ticks(position_qty=position.qty, mid=feat.mid) >= self.cfg.exit_adverse_ticks:
            return "adverse_ticks"

        if self.cfg.exit_no_trade_after_ms > 0 and decision is not None and decision.action == "NO_TRADE":
            if self._position_no_trade_since_ts is None:
                self._position_no_trade_since_ts = feat.ts
            if feat.ts - self._position_no_trade_since_ts >= self.cfg.exit_no_trade_after_ms:
                return "no_trade_timeout"
        else:
            self._position_no_trade_since_ts = None

        if self.cfg.exit_illiquid_after_ms > 0 and regime == "ILLIQUID":
            if self._position_illiquid_since_ts is None:
                self._position_illiquid_since_ts = feat.ts
            if feat.ts - self._position_illiquid_since_ts >= self.cfg.exit_illiquid_after_ms:
                return "illiquid_timeout"
        else:
            self._position_illiquid_since_ts = None

        return None

    def _adverse_ticks(self, *, position_qty: float, mid: float | None) -> float:
        open_trade = self._open_trade
        if open_trade is None or mid is None:
            return 0.0
        tick_size = max(self.cfg.tick_size, 1e-12)
        if position_qty > 0:
            return max(0.0, (open_trade.entry_price - mid) / tick_size)
        if position_qty < 0:
            return max(0.0, (mid - open_trade.entry_price) / tick_size)
        return 0.0

    def _can_reprice(self, order: WorkingOrder, desired_price: float | None) -> bool:
        if desired_price is None or desired_price == order.price:
            return False
        now_ms = int(time.time() * 1_000)
        last_reprice_ts = order.last_reprice_ts or order.ack_ts or order.submit_ts
        return order.chase_count < self.cfg.max_chase_count and now_ms - last_reprice_ts >= self.cfg.reprice_interval_ms

    def _place_urgent_exit(self) -> None:
        self._place_or_replace_exit(post_only=False, existing=self.execution.get_working_exit(), tag="EXIT:urgent")

    def _place_or_replace_exit(self, *, post_only: bool, existing: WorkingOrder | None, tag: str = "EXIT") -> None:
        feat = self.engine.last_evaluation.feature_snapshot if self.engine.last_evaluation is not None else None
        position = self.execution.position
        if feat is None or position.qty == 0:
            return
        side = "SELL" if position.qty > 0 else "BUY"
        price = self._exit_price(post_only=post_only, feat=feat)
        if price is None:
            return
        qty = abs(position.qty)
        if existing is not None:
            if existing.is_post_only != post_only:
                self.execution.cancel(existing.client_order_id)
                self.stats.record_cancel()
                self._record_order("exit_cancel_replace", existing)
                self._paper_order_meta.pop(existing.client_order_id, None)
            else:
                old_client_order_id = existing.client_order_id
                new_client_order_id = self.execution.replace(existing.client_order_id, price, qty)
                if new_client_order_id is not None:
                    self.stats.record_cancel()
                    self._paper_order_meta.pop(old_client_order_id, None)
                    new_order = self.execution.working_orders[new_client_order_id]
                    self._register_paper_order(new_order, feat)
                    self._record_order("exit_repriced", new_order)
                return
        client_order_id = self.execution.place_exit(side=side, price=price, qty=qty, post_only=post_only, tag=tag)
        order = self.execution.working_orders[client_order_id]
        self._register_paper_order(order, feat)
        self._record_order("exit_submitted", order)

    def _register_paper_order(self, order: WorkingOrder, feat: FeatureSnapshot) -> None:
        if order.side == "BUY":
            fill_eta_ms = feat.fill_eta_bid1_ms
            fill_probability = float(feat.fill_prob_bid1_2s or 0.0)
        else:
            fill_eta_ms = feat.fill_eta_ask1_ms
            fill_probability = float(feat.fill_prob_ask1_2s or 0.0)
        self._paper_order_meta[order.client_order_id] = PaperOrderMeta(
            registered_ts=feat.ts,
            fill_eta_ms=fill_eta_ms,
            fill_probability=max(0.0, min(1.0, fill_probability)),
            fill_draw=self._fill_draw(order.client_order_id),
        )

    def _simulate_fills(self) -> None:
        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return
        feat = evaluation.feature_snapshot
        for order in list(self.execution.get_open_orders()):
            fill_price = self._paper_fill_price(order, feat)
            if fill_price is None:
                continue
            self._apply_paper_fill(order, fill_price=fill_price, fill_ts=feat.ts)

    def force_flatten(self, *, reason: str = "end_of_run") -> dict | None:
        """Flatten the simulated position at the current touch before final summary."""

        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return None
        feat = evaluation.feature_snapshot
        position = self.execution.position
        if position.qty == 0:
            return None

        for order in list(self.execution.get_open_orders()):
            if self.execution.cancel(order.client_order_id):
                self.stats.record_cancel()
                self._record_order("forced_flatten_cancel", order)
            self._paper_order_meta.pop(order.client_order_id, None)

        side = "SELL" if position.qty > 0 else "BUY"
        fill_price = feat.best_bid if side == "SELL" else feat.best_ask
        if fill_price is None:
            logger.warning("%s cannot force-flatten paper position without touch quote", self.symbol)
            return None

        client_order_id = self.execution.place_exit(
            side=side,
            price=fill_price,
            qty=abs(position.qty),
            post_only=False,
            tag=f"FORCED_FLATTEN:{reason}",
        )
        order = self.execution.working_orders[client_order_id]
        self._record_order("forced_flatten_submitted", order)
        payload = self._apply_paper_fill(
            order,
            fill_price=fill_price,
            fill_ts=feat.ts,
            event_type="paper_forced_flatten",
            forced_flatten=True,
            fill_reason=reason,
        )
        self._mark_to_market()
        return payload

    def _apply_paper_fill(
        self,
        order: WorkingOrder,
        *,
        fill_price: float,
        fill_ts: int,
        event_type: str = "paper_fill",
        forced_flatten: bool = False,
        fill_reason: str | None = None,
    ) -> dict:
        fill_qty = order.remaining_qty
        venue_order_id = int(order.venue_order_id) if order.venue_order_id is not None else None
        previous_realized = self.execution.position.realized_pnl
        filled = self.execution.on_fill(
            {
                "oid": venue_order_id,
                "order_id": venue_order_id,
                "px": fill_price,
                "price": fill_price,
                "sz": fill_qty,
                "size": fill_qty,
                "timestamp": fill_ts,
            }
        )
        self.adapter.mark_terminal(venue_order_id)
        fee = self._fill_fee(fill_qty=fill_qty, fill_price=fill_price, is_post_only=order.is_post_only)
        self.stats.record_fill(
            ts=fill_ts,
            price=fill_price,
            fee=fee,
            is_entry=order.is_entry,
            forced_flatten=forced_flatten,
        )
        pnl_delta = self.execution.position.realized_pnl - previous_realized - fee
        if pnl_delta != 0:
            self.risk.record_realized_pnl(pnl_delta)
        self._paper_order_meta.pop(order.client_order_id, None)

        payload = {
            "event_type": event_type,
            "client_order_id": order.client_order_id,
            "venue_order_id": venue_order_id,
            "symbol": self.symbol,
            "side": order.side,
            "price": fill_price,
            "qty": fill_qty,
            "post_only": order.is_post_only,
            "is_entry": order.is_entry,
            "fee": fee,
            "forced_flatten": forced_flatten,
            "fill_reason": fill_reason,
            "timestamp": fill_ts,
        }
        if self.recorder is not None:
            self.recorder.log_fill(payload)
        if order.is_entry:
            self._open_trade = PaperOpenTrade(
                entry_ts=fill_ts,
                entry_side=order.side,
                entry_price=fill_price,
                qty=fill_qty,
                entry_fee=fee,
                entry_post_only=order.is_post_only,
                entry_action=order.tag,
                entry_client_order_id=order.client_order_id,
            )
        else:
            self._record_trade_summary(
                exit_order=order,
                exit_price=fill_price,
                exit_qty=fill_qty,
                exit_fee=fee,
                exit_ts=fill_ts,
                forced_flatten=forced_flatten,
                fill_reason=fill_reason,
            )
        if filled is not None:
            self._record_order("fill", filled)
        return payload

    def _paper_fill_price(self, order: WorkingOrder, feat: FeatureSnapshot) -> float | None:
        if order.remaining_qty <= 0:
            return None
        if not order.is_post_only:
            if order.side == "BUY":
                return feat.best_ask
            return feat.best_bid

        crossed = False
        if order.side == "BUY" and feat.best_ask is not None and feat.best_ask <= order.price:
            crossed = True
        if order.side == "SELL" and feat.best_bid is not None and feat.best_bid >= order.price:
            crossed = True
        if crossed:
            return order.price

        meta = self._paper_order_meta.get(order.client_order_id)
        if meta is None or meta.fill_eta_ms is None:
            return None
        age_ms = feat.ts - meta.registered_ts
        if age_ms < meta.fill_eta_ms or meta.fill_draw > meta.fill_probability:
            return None
        if not self._is_resting_at_best(order, feat):
            return None
        return order.price

    def _is_resting_at_best(self, order: WorkingOrder, feat: FeatureSnapshot) -> bool:
        if order.side == "BUY":
            return feat.best_bid is not None and order.price >= feat.best_bid
        return feat.best_ask is not None and order.price <= feat.best_ask

    def _mark_to_market(self) -> None:
        feat = self.engine.last_evaluation.feature_snapshot if self.engine.last_evaluation is not None else None
        position = self.execution.position
        last_mid = feat.mid if feat is not None else None
        if last_mid is None or position.qty == 0:
            position.unrealized_pnl = 0.0
        elif position.qty > 0:
            position.unrealized_pnl = position.qty * (last_mid - position.avg_price)
        else:
            position.unrealized_pnl = abs(position.qty) * (position.avg_price - last_mid)
        self.stats.update_position(
            qty=position.qty,
            avg_price=position.avg_price,
            realized_pnl=position.realized_pnl,
            unrealized_pnl=position.unrealized_pnl,
            last_mid=last_mid,
        )

    def _fill_fee(self, *, fill_qty: float, fill_price: float, is_post_only: bool) -> float:
        fee_bps = self.cfg.maker_fee_bps if is_post_only else self.cfg.taker_fee_bps
        return fill_qty * fill_price * fee_bps / 10_000.0

    @staticmethod
    def _fill_draw(client_order_id: str) -> float:
        digest = hashlib.sha1(client_order_id.encode("utf-8")).digest()
        raw = int.from_bytes(digest[:8], "big")
        return raw / float(2**64 - 1)

    def _entry_price(self, *, side: str, post_only: bool, feat: FeatureSnapshot) -> float | None:
        if side == "BUY":
            return feat.best_bid if post_only else feat.best_ask
        return feat.best_ask if post_only else feat.best_bid

    def _exit_price(self, *, post_only: bool, feat: FeatureSnapshot) -> float | None:
        if self.execution.position.qty == 0:
            return None
        if self.execution.position.qty > 0:
            return feat.best_ask if post_only else feat.best_bid
        return feat.best_bid if post_only else feat.best_ask

    def _record_order(self, event_type: str, order: WorkingOrder, **extra_fields: object) -> None:
        if self.recorder is None:
            return
        payload = {
            "event_type": event_type,
            "client_order_id": order.client_order_id,
            "venue_order_id": order.venue_order_id,
            "side": order.side,
            "price": order.price,
            "qty": order.qty,
            "remaining_qty": order.remaining_qty,
            "state": order.state,
            "is_entry": order.is_entry,
            "post_only": order.is_post_only,
            "submit_ts": order.submit_ts,
            "ack_ts": order.ack_ts,
            "done_ts": order.done_ts,
            "tag": order.tag,
            "cum_filled_qty": order.cum_filled_qty,
            "avg_fill_price": order.avg_fill_price,
        }
        payload.update(extra_fields)
        self.recorder.log_order_lifecycle(payload)

    def _record_trade_summary(
        self,
        *,
        exit_order: WorkingOrder,
        exit_price: float,
        exit_qty: float,
        exit_fee: float,
        exit_ts: int,
        forced_flatten: bool,
        fill_reason: str | None,
    ) -> None:
        open_trade = self._open_trade
        if open_trade is None:
            return
        qty = min(open_trade.qty, exit_qty)
        if open_trade.entry_side == "BUY":
            gross_pnl = qty * (exit_price - open_trade.entry_price)
            direction = "LONG"
        else:
            gross_pnl = qty * (open_trade.entry_price - exit_price)
            direction = "SHORT"
        fees = open_trade.entry_fee + exit_fee
        summary = {
            "event_type": "paper_trade_summary",
            "symbol": self.symbol,
            "direction": direction,
            "qty": qty,
            "entry_ts": open_trade.entry_ts,
            "exit_ts": exit_ts,
            "holding_ms": max(0, exit_ts - open_trade.entry_ts),
            "entry_side": open_trade.entry_side,
            "exit_side": exit_order.side,
            "entry_price": open_trade.entry_price,
            "exit_price": exit_price,
            "entry_post_only": open_trade.entry_post_only,
            "exit_post_only": exit_order.is_post_only,
            "entry_action": open_trade.entry_action,
            "exit_action": exit_order.tag,
            "entry_client_order_id": open_trade.entry_client_order_id,
            "exit_client_order_id": exit_order.client_order_id,
            "gross_pnl": gross_pnl,
            "fees": fees,
            "net_pnl": gross_pnl - fees,
            "forced_flatten": forced_flatten,
            "fill_reason": fill_reason,
        }
        self.stats.record_trade_summary()
        if self.recorder is not None:
            self.recorder.log_trade_summary(summary)
        self._open_trade = None

    def _maybe_log_status(self) -> None:
        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return
        now_ms = int(time.time() * 1_000)
        if now_ms - self.last_print_ts < self.print_every_ms:
            return
        self.last_print_ts = now_ms
        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        position = self.execution.position
        logger.info(
            "%s paper decision=%s regime=%s pos=%.6f avg=%.5f pnl_gross=%.4f pnl_net=%.4f fills=%d spread_ticks=%s",
            self.symbol,
            decision.action,
            decision.regime,
            position.qty,
            position.avg_price,
            position.realized_pnl + position.unrealized_pnl,
            self.stats.net_pnl,
            self.stats.fills,
            f"{feat.spread_ticks:.2f}" if feat.spread_ticks is not None else "n/a",
        )
