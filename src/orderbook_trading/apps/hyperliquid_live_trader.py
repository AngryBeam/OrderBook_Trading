"""Guarded live trader for Hyperliquid using the V1 signal and OMS stack."""

from __future__ import annotations

import argparse
import asyncio
import logging
import time

from orderbook_trading.adapters.hyperliquid.gateway import HyperliquidGateway
from orderbook_trading.adapters.hyperliquid.private_ws import HyperliquidPrivateWebSocketClient
from orderbook_trading.adapters.hyperliquid.rest import HyperliquidRestClient
from orderbook_trading.adapters.hyperliquid.rules import load_perp_symbol_info
from orderbook_trading.adapters.hyperliquid.sdk_execution import HyperliquidSdkExecutionClient
from orderbook_trading.config import load_hyperliquid_credentials
from orderbook_trading.execution.execution_manager import ExecutionManager
from orderbook_trading.execution.models import WorkingOrder
from orderbook_trading.execution.order_state_machine import derive_strategy_state
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.risk.risk_manager import RiskManager
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.profiles import apply_strategy_profile
from orderbook_trading.strategy.strategy_engine import StrategyEngine


logger = logging.getLogger(__name__)


ENTRY_ACTIONS = {"LONG_PASSIVE", "LONG_AGGRESSIVE", "SHORT_PASSIVE", "SHORT_AGGRESSIVE"}
EXIT_ACTIONS = {"URGENT_EXIT_LONG", "URGENT_EXIT_SHORT"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the live OrderBook_Trading Hyperliquid trader")
    parser.add_argument("--coin", default="BTC", help="Perp coin to monitor")
    parser.add_argument("--testnet", action="store_true", help="Use Hyperliquid testnet")
    parser.add_argument("--duration", type=float, default=20.0, help="How long to run before stopping")
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    parser.add_argument("--print-every-ms", type=int, default=1_000, help="Summary print cadence")
    parser.add_argument("--size", type=float, default=0.002, help="Base order size")
    parser.add_argument("--max-position-qty", type=float, default=0.002, help="Maximum position size")
    parser.add_argument("--record-dir", help="Optional directory for replay-ready NDJSON logs")
    parser.add_argument("--enable-orders", action="store_true", help="Actually place/cancel orders")
    parser.add_argument(
        "--confirm-mainnet",
        action="store_true",
        help="Required together with --enable-orders when not using --testnet",
    )
    return parser


class LiveTrader:
    def __init__(
        self,
        *,
        coin: str,
        cfg: StrategyConfig,
        engine: StrategyEngine,
        risk: RiskManager,
        execution: ExecutionManager | None,
        recorder: Recorder | None,
        print_every_ms: int,
    ):
        self.coin = coin
        self.cfg = cfg
        self.engine = engine
        self.risk = risk
        self.execution = execution
        self.recorder = recorder
        self.print_every_ms = print_every_ms
        self.last_print_ts = 0

    def on_book_snapshot(self, snapshot: object) -> None:
        if self.recorder is not None:
            self.recorder.log_market_event("book_snapshot", snapshot)
        self.engine.on_book_snapshot(snapshot)
        self._after_market_event()

    def on_trade(self, trade: object) -> None:
        if self.recorder is not None:
            self.recorder.log_market_event("trade", trade)
        self.engine.on_trade(trade)
        self._after_market_event()

    def on_open_orders(self, orders: list[dict]) -> None:
        if self.execution is None:
            return
        symbol_orders = [order for order in orders if str(order.get("coin", "")).upper() == self.coin.upper()]
        self.execution.apply_open_orders_snapshot(symbol_orders)

    def on_fills(self, fills: list[dict]) -> None:
        if self.execution is None:
            return
        for fill in fills:
            if str(fill.get("coin", "")).upper() != self.coin.upper():
                continue
            previous_realized = self.execution.position.realized_pnl
            order = self.execution.on_fill(fill)
            if self.recorder is not None:
                self.recorder.log_fill(fill)
            if order is not None:
                self._record_order("fill", order)
            pnl_delta = self.execution.position.realized_pnl - previous_realized
            if pnl_delta != 0:
                self.risk.record_realized_pnl(pnl_delta)

    def _after_market_event(self) -> None:
        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return
        if self.recorder is not None:
            self.recorder.log_feature_snapshot(evaluation.feature_snapshot)
            self.recorder.log_decision(evaluation.decision)
        self._drive_orders()
        self._maybe_log_status()

    def _drive_orders(self) -> None:
        if self.execution is None:
            return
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
                self._record_order("cancel_entry_halt", entry_order)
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
            client_order_id = self.execution.place_entry(side=side, price=price, qty=qty, post_only=post_only, tag=decision.action)
            self._record_order("entry_submitted", self.execution.working_orders[client_order_id])
            return

        if state == "WORKING_ENTRY" and entry_order is not None:
            if self._entry_invalid(entry_order):
                self.execution.cancel(entry_order.client_order_id)
                self._record_order("entry_canceled", entry_order)
                return
            desired_price = self._entry_price(side=entry_order.side, post_only=entry_order.is_post_only, feat=feat)
            if self._can_reprice(entry_order, desired_price):
                new_client_order_id = self.execution.replace(entry_order.client_order_id, desired_price)
                if new_client_order_id is not None:
                    self._record_order("entry_repriced", self.execution.working_orders[new_client_order_id])
            return

        if state in {"LONG_ACTIVE", "SHORT_ACTIVE"}:
            urgent_exit = decision.action in EXIT_ACTIONS or self.risk.should_hard_stop(feat, position)
            take_profit = self.risk.should_take_profit(feat, position)
            if urgent_exit:
                if exit_order is None or exit_order.is_post_only or self._exit_price(post_only=False, feat=feat) != exit_order.price:
                    self._place_or_replace_exit(post_only=False, existing=exit_order)
                return
            if take_profit and exit_order is None:
                self._place_or_replace_exit(post_only=True, existing=exit_order)
            return

        if state == "WORKING_EXIT" and exit_order is not None and abs(position.qty) > 0:
            urgent_exit = decision.action in EXIT_ACTIONS or self.risk.should_hard_stop(feat, position)
            desired_price = self._exit_price(post_only=not urgent_exit, feat=feat)
            if self._can_reprice(exit_order, desired_price):
                new_client_order_id = self.execution.replace(exit_order.client_order_id, desired_price)
                if new_client_order_id is not None:
                    self._record_order("exit_repriced", self.execution.working_orders[new_client_order_id])

    def _entry_invalid(self, order: WorkingOrder) -> bool:
        evaluation = self.engine.last_evaluation
        if evaluation is None:
            return False
        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        now_ms = int(time.time() * 1_000)
        order_age_ms = now_ms - order.submit_ts
        score = decision.score_long if order.side == "BUY" else decision.score_short
        queue_eta = feat.fill_eta_bid1_ms if order.side == "BUY" else feat.fill_eta_ask1_ms
        return (
            decision.action == "NO_TRADE"
            or feat.regime in {"TOXIC", "ILLIQUID", "STALE"}
            or score < self.cfg.cancel_score
            or order_age_ms > self.cfg.max_order_age_ms
            or (queue_eta is not None and queue_eta > self.cfg.max_entry_eta_ms)
        )

    def _can_reprice(self, order: WorkingOrder, desired_price: float | None) -> bool:
        if desired_price is None or desired_price == order.price:
            return False
        now_ms = int(time.time() * 1_000)
        last_reprice_ts = order.last_reprice_ts or order.ack_ts or order.submit_ts
        return (
            order.chase_count < self.cfg.max_chase_count
            and now_ms - last_reprice_ts >= self.cfg.reprice_interval_ms
        )

    def _place_urgent_exit(self) -> None:
        self._place_or_replace_exit(post_only=False, existing=self.execution.get_working_exit() if self.execution is not None else None)

    def _place_or_replace_exit(self, *, post_only: bool, existing: WorkingOrder | None) -> None:
        if self.execution is None:
            return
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
                self._record_order("exit_cancel_replace", existing)
            else:
                new_client_order_id = self.execution.replace(existing.client_order_id, price, qty)
                if new_client_order_id is not None:
                    self._record_order("exit_repriced", self.execution.working_orders[new_client_order_id])
                return
        client_order_id = self.execution.place_exit(side=side, price=price, qty=qty, post_only=post_only, tag="EXIT")
        self._record_order("exit_submitted", self.execution.working_orders[client_order_id])

    def _entry_price(self, *, side: str, post_only: bool, feat: object) -> float | None:
        if side == "BUY":
            return feat.best_bid if post_only else feat.best_ask
        return feat.best_ask if post_only else feat.best_bid

    def _exit_price(self, *, post_only: bool, feat: object) -> float | None:
        if self.execution is None or self.execution.position.qty == 0:
            return None
        if self.execution.position.qty > 0:
            return feat.best_ask if post_only else feat.best_bid
        return feat.best_bid if post_only else feat.best_ask

    def _record_order(self, event_type: str, order: WorkingOrder) -> None:
        if self.recorder is None:
            return
        self.recorder.log_order_lifecycle(
            {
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
        )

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
        position = self.execution.position if self.execution is not None else None
        logger.info(
            "Decision %s regime=%s L=%.3f S=%.3f pos=%.6f avg=%.2f spread_ticks=%s qbid=%.2f qask=%.2f",
            decision.action,
            decision.regime,
            decision.score_long,
            decision.score_short,
            position.qty if position is not None else 0.0,
            position.avg_price if position is not None else 0.0,
            f"{feat.spread_ticks:.2f}" if feat.spread_ticks is not None else "n/a",
            feat.fill_prob_bid1_2s or 0.0,
            feat.fill_prob_ask1_2s or 0.0,
        )


async def run(args: argparse.Namespace) -> int:
    if args.enable_orders and not args.testnet and not args.confirm_mainnet:
        raise ValueError("--confirm-mainnet is required when --enable-orders is used without --testnet")

    rest_client = HyperliquidRestClient(testnet=args.testnet)
    symbol_info = load_perp_symbol_info(rest_client, args.coin)
    cfg = apply_strategy_profile(
        StrategyConfig(
            symbol=symbol_info.coin,
            tick_size=symbol_info.tick_size,
            base_order_qty=args.size,
            max_position_qty=args.max_position_qty,
            maker_fee_bps=symbol_info.maker_fee_bps,
            taker_fee_bps=symbol_info.taker_fee_bps,
        ),
        venue="hyperliquid",
    )
    engine = StrategyEngine(cfg)
    risk = RiskManager(cfg)
    recorder = Recorder(args.record_dir) if args.record_dir else None

    execution: ExecutionManager | None = None
    private_ws: HyperliquidPrivateWebSocketClient | None = None
    if args.enable_orders:
        credentials = load_hyperliquid_credentials(testnet=args.testnet)
        execution = ExecutionManager(HyperliquidSdkExecutionClient(credentials), symbol=symbol_info.coin)
        private_ws = HyperliquidPrivateWebSocketClient(
            wallet_address=credentials.account_address,
            testnet=args.testnet,
        )

    trader = LiveTrader(
        coin=args.coin,
        cfg=cfg,
        engine=engine,
        risk=risk,
        execution=execution,
        recorder=recorder,
        print_every_ms=args.print_every_ms,
    )

    gateway = HyperliquidGateway(
        symbol=symbol_info.coin,
        testnet=args.testnet,
        on_book_snapshot=trader.on_book_snapshot,
        on_trade=trader.on_trade,
        on_error=lambda exc: logger.warning("Gateway error: %s", exc),
    )

    if private_ws is not None:
        private_ws.on_open_orders = trader.on_open_orders
        private_ws.on_fills = trader.on_fills
        private_ws.on_error = lambda exc: logger.warning("Private gateway error: %s", exc)

    logger.info(
        "Starting %s trader for %s in %s mode size=%.6f max_position=%.6f",
        "live" if args.enable_orders else "shadow",
        args.coin,
        "testnet" if args.testnet else "mainnet",
        args.size,
        args.max_position_qty,
    )

    await gateway.start(include_trades=True)
    if private_ws is not None:
        await private_ws.start()

    await asyncio.sleep(args.duration)

    if private_ws is not None:
        await private_ws.stop()
    await gateway.stop()
    if recorder is not None:
        recorder.close()
    rest_client.close()
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
