"""Smoke test for Hyperliquid connectivity and optional testnet order flow."""

from __future__ import annotations

import argparse
import asyncio
import logging
import time
from dataclasses import dataclass, field

from orderbook_trading.adapters.hyperliquid.private_ws import HyperliquidPrivateWebSocketClient
from orderbook_trading.adapters.hyperliquid.public_ws import HyperliquidPublicWebSocketClient
from orderbook_trading.adapters.hyperliquid.rest import HyperliquidRestClient
from orderbook_trading.adapters.hyperliquid.rules import (
    extract_best_bid_ask,
    load_perp_symbol_info,
    normalize_limit_price,
    quantize_size,
)
from orderbook_trading.adapters.hyperliquid.sdk_execution import HyperliquidSdkExecutionClient
from orderbook_trading.config import load_hyperliquid_credentials
from orderbook_trading.core.local_order_book import LocalOrderBook
from orderbook_trading.core.trade_tape import TradeTape
from orderbook_trading.core.types import TradePrint


logger = logging.getLogger(__name__)


@dataclass
class SmokeCounters:
    public_book_messages: int = 0
    public_trade_messages: int = 0
    private_open_order_snapshots: int = 0
    private_fill_updates: int = 0
    private_state_updates: int = 0
    open_order_count: int = 0
    fills_seen: int = 0
    errors: list[str] = field(default_factory=list)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Hyperliquid smoke test for OrderBook_Trading")
    parser.add_argument("--coin", default="BTC", help="Perp coin symbol, for example BTC")
    parser.add_argument("--duration", type=float, default=8.0, help="WebSocket capture duration in seconds")
    parser.add_argument("--testnet", action="store_true", help="Use testnet credentials and endpoints")
    parser.add_argument(
        "--place-test-order",
        action="store_true",
        help="Place a tiny post-only buy order, wait briefly, then cancel it",
    )
    parser.add_argument(
        "--size",
        type=float,
        default=0.002,
        help="Order size for --place-test-order. Default follows your requested 0.002 BTC.",
    )
    parser.add_argument(
        "--price-offset-bps",
        type=float,
        default=100.0,
        help="How far below best bid the post-only buy should rest, in bps",
    )
    parser.add_argument(
        "--order-rest-seconds",
        type=float,
        default=3.0,
        help="How long to leave the test order resting before cancellation",
    )
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    return parser


async def run_smoke_test(args: argparse.Namespace) -> int:
    credentials = load_hyperliquid_credentials(testnet=args.testnet)
    rest_client = HyperliquidRestClient(testnet=args.testnet)
    execution_client = HyperliquidSdkExecutionClient(credentials)
    counters = SmokeCounters()

    local_book = LocalOrderBook(depth_cap=25)
    trade_tape = TradeTape()

    logger.info("Loaded %s credentials for %s", "testnet" if args.testnet else "mainnet", credentials.redacted_account_address)

    meta = rest_client.get_meta()
    universe = meta.get("universe", []) if isinstance(meta, dict) else []
    logger.info("Loaded meta universe with %d markets", len(universe))

    l2_book = rest_client.get_l2_book(args.coin)
    best_bid, best_ask = extract_best_bid_ask(l2_book)
    logger.info("REST %s book: best_bid=%.6f best_ask=%.6f", args.coin, best_bid, best_ask)

    book_levels = l2_book.get("levels", [[], []])
    bid_updates = [(float(level["px"]), float(level["sz"])) for level in book_levels[0][:25]]
    ask_updates = [(float(level["px"]), float(level["sz"])) for level in book_levels[1][:25]]
    local_book.load_snapshot(
        bid_updates,
        ask_updates,
        seq=int(l2_book.get("time", int(time.time() * 1000))),
        exchange_ts=int(l2_book.get("time", int(time.time() * 1000))),
    )

    user_state = execution_client.get_user_state()
    margin_summary = user_state.get("marginSummary", {}) if isinstance(user_state, dict) else {}
    logger.info(
        "User state loaded: accountValue=%s withdrawable=%s",
        margin_summary.get("accountValue", "n/a"),
        margin_summary.get("withdrawable", "n/a"),
    )

    def on_public_book(coin: str, book: dict) -> None:
        counters.public_book_messages += 1
        levels = book.get("levels", [[], []])
        bids = [(float(level["px"]), float(level["sz"])) for level in levels[0][:25]]
        asks = [(float(level["px"]), float(level["sz"])) for level in levels[1][:25]]
        local_book.load_snapshot(
            bids,
            asks,
            seq=int(book.get("time", int(time.time() * 1000))),
            exchange_ts=int(book.get("time", int(time.time() * 1000))),
        )

    def on_public_trades(coin: str, trades: list[dict]) -> None:
        counters.public_trade_messages += len(trades)
        for trade in trades:
            side = "BUY" if str(trade.get("side", "")).upper() == "B" else "SELL"
            trade_tape.add(
                TradePrint(
                    symbol=coin,
                    price=float(trade["px"]),
                    qty=float(trade["sz"]),
                    side=side,
                    exchange_ts=int(trade["time"]),
                    recv_ts=int(time.time() * 1000),
                    mono_ts=time.monotonic_ns(),
                )
            )

    def on_open_orders(orders: list[dict]) -> None:
        counters.private_open_order_snapshots += 1
        counters.open_order_count = len(orders)

    def on_fills(fills: list[dict]) -> None:
        counters.private_fill_updates += 1
        counters.fills_seen += len(fills)

    def on_state(_: dict) -> None:
        counters.private_state_updates += 1

    def on_error(exc: Exception) -> None:
        counters.errors.append(str(exc))
        logger.warning("WebSocket error: %s", exc)

    public_ws = HyperliquidPublicWebSocketClient(
        testnet=args.testnet,
        on_book=on_public_book,
        on_trades=on_public_trades,
        on_error=on_error,
    )
    private_ws = HyperliquidPrivateWebSocketClient(
        wallet_address=credentials.account_address,
        testnet=args.testnet,
        on_open_orders=on_open_orders,
        on_fills=on_fills,
        on_clearinghouse_state=on_state,
        on_error=on_error,
    )

    await public_ws.subscribe_coin(args.coin, include_trades=True)
    await public_ws.start()
    await private_ws.start()

    order_oid: int | None = None
    order_error: str | None = None
    if args.place_test_order:
        symbol_info = load_perp_symbol_info(rest_client, args.coin)
        size = quantize_size(args.size, symbol_info.sz_decimals)
        resting_price = normalize_limit_price(
            best_bid * (1.0 - (args.price_offset_bps / 10_000.0)),
            sz_decimals=symbol_info.sz_decimals,
            is_spot=False,
        )
        logger.info(
            "Submitting %s post-only test buy: size=%s price=%.6f offset_bps=%.2f",
            args.coin,
            size,
            resting_price,
            args.price_offset_bps,
        )
        order_result = execution_client.place_limit_order(
            coin=args.coin,
            is_buy=True,
            size=size,
            price=resting_price,
            tif="Alo",
            reduce_only=False,
        )
        order_oid = order_result.oid
        order_error = order_result.error
        if order_result.success:
            logger.info("Test order accepted with oid=%s", order_oid)
            await asyncio.sleep(args.order_rest_seconds)
            if order_oid is not None:
                cancel_result = execution_client.cancel_order(coin=args.coin, oid=order_oid)
                if cancel_result.success:
                    logger.info("Canceled test order oid=%s", order_oid)
                else:
                    logger.warning("Cancel failed for oid=%s: %s", order_oid, cancel_result.error)
        else:
            logger.warning("Test order was rejected: %s", order_error)

    await asyncio.sleep(args.duration)
    await public_ws.stop()
    await private_ws.stop()
    rest_client.close()

    logger.info(
        "Summary: public_book_messages=%d public_trade_messages=%d private_open_order_snapshots=%d private_fill_updates=%d private_state_updates=%d open_order_count=%d fills_seen=%d spread=%.6f",
        counters.public_book_messages,
        counters.public_trade_messages,
        counters.private_open_order_snapshots,
        counters.private_fill_updates,
        counters.private_state_updates,
        counters.open_order_count,
        counters.fills_seen,
        local_book.spread() or float("nan"),
    )

    if args.place_test_order and order_oid is None:
        logger.error("Test order did not get an oid. error=%s", order_error)
        return 2
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return asyncio.run(run_smoke_test(args))


if __name__ == "__main__":
    raise SystemExit(main())

