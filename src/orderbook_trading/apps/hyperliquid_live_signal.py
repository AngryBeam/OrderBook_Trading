"""Live Hyperliquid data-to-signal app."""

from __future__ import annotations

import argparse
import asyncio
import logging
import time

from orderbook_trading.adapters.hyperliquid.gateway import HyperliquidGateway
from orderbook_trading.adapters.hyperliquid.rest import HyperliquidRestClient
from orderbook_trading.adapters.hyperliquid.rules import load_perp_symbol_info
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.profiles import apply_strategy_profile
from orderbook_trading.strategy.strategy_engine import StrategyEngine


logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the live OrderBook_Trading Hyperliquid signal pipeline")
    parser.add_argument("--coin", default="BTC", help="Perp coin to monitor")
    parser.add_argument("--testnet", action="store_true", help="Use Hyperliquid testnet")
    parser.add_argument("--duration", type=float, default=20.0, help="How long to run before stopping")
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    parser.add_argument("--print-every-ms", type=int, default=1_000, help="Summary print cadence")
    parser.add_argument("--record-dir", help="Optional directory for replay-ready NDJSON logs")
    return parser


async def run(args: argparse.Namespace) -> int:
    rest_client = HyperliquidRestClient(testnet=args.testnet)
    symbol_info = load_perp_symbol_info(rest_client, args.coin)
    cfg = apply_strategy_profile(
        StrategyConfig(
            symbol=symbol_info.coin,
            tick_size=symbol_info.tick_size,
            base_order_qty=symbol_info.step_size,
            maker_fee_bps=symbol_info.maker_fee_bps,
            taker_fee_bps=symbol_info.taker_fee_bps,
        ),
        venue="hyperliquid",
    )
    engine = StrategyEngine(cfg)
    recorder = Recorder(args.record_dir) if args.record_dir else None

    last_print_ts = 0

    def record_evaluation() -> None:
        evaluation = engine.last_evaluation
        if evaluation is None or recorder is None:
            return
        recorder.log_feature_snapshot(evaluation.feature_snapshot)
        recorder.log_decision(evaluation.decision)

    def maybe_log_state() -> None:
        nonlocal last_print_ts
        evaluation = engine.last_evaluation
        if evaluation is None:
            return
        now_ms = int(time.time() * 1_000)
        if now_ms - last_print_ts < args.print_every_ms:
            return
        last_print_ts = now_ms
        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        logger.info(
            "Decision %s regime=%s L=%.3f S=%.3f spread_ticks=%s imb5=%.3f ofi500=%.3f avi500=%.3f fill_prob_bid=%.2f etd_bid=%.1f etd_ask=%.1f",
            decision.action,
            decision.regime,
            decision.score_long,
            decision.score_short,
            f"{feat.spread_ticks:.2f}" if feat.spread_ticks is not None else "n/a",
            feat.imbalance_5 or 0.0,
            feat.ofi_500ms or 0.0,
            feat.avi_500ms or 0.0,
            feat.fill_prob_bid1_2s or 0.0,
            feat.etd_bid_1_3_ms or float("inf"),
            feat.etd_ask_1_3_ms or float("inf"),
        )

    def handle_book_snapshot(snapshot: object) -> None:
        if recorder is not None:
            recorder.log_market_event("book_snapshot", snapshot)
        engine.on_book_snapshot(snapshot)
        record_evaluation()
        maybe_log_state()

    def handle_trade(trade: object) -> None:
        if recorder is not None:
            recorder.log_market_event("trade", trade)
        engine.on_trade(trade)
        record_evaluation()
        maybe_log_state()

    gateway = HyperliquidGateway(
        symbol=symbol_info.coin,
        testnet=args.testnet,
        on_book_snapshot=handle_book_snapshot,
        on_trade=handle_trade,
        on_error=lambda exc: logger.warning("Gateway error: %s", exc),
    )

    await gateway.start(include_trades=True)
    await asyncio.sleep(args.duration)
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
