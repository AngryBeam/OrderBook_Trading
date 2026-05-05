"""Authenticated Binance USD-M smoke test that places and cancels one post-only testnet order."""

from __future__ import annotations

import argparse
import logging
import math

from orderbook_trading.adapters.binance.execution import BinanceUsdmExecutionClient
from orderbook_trading.adapters.binance.rest import BinanceUsdmRestClient
from orderbook_trading.adapters.binance.rules import load_usdm_symbol_info
from orderbook_trading.config import load_binance_credentials


logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Binance USD-M smoke test")
    parser.add_argument("--symbol", default="ETHUSDC", help="Binance USD-M symbol")
    parser.add_argument("--testnet", action="store_true", help="Use Binance USD-M testnet")
    parser.add_argument("--qty", type=float, help="Order quantity; defaults to the smallest valid quantity above min notional")
    parser.add_argument("--side", choices=("BUY", "SELL"), default="BUY", help="Order side")
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    return parser


def _round_up_to_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    return math.ceil(value / step) * step


def main() -> int:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    credentials = load_binance_credentials(testnet=args.testnet)
    rest_client = BinanceUsdmRestClient(testnet=args.testnet)
    execution_client = BinanceUsdmExecutionClient(credentials)

    try:
        symbol_info = load_usdm_symbol_info(rest_client, args.symbol)
        depth = rest_client.get_depth(symbol_info.symbol, limit=20)
        bids = depth.get("bids") or []
        asks = depth.get("asks") or []
        if not bids or not asks:
            raise ValueError(f"No depth returned for {symbol_info.symbol}")

        best_bid = float(bids[0][0])
        best_ask = float(asks[0][0])
        qty = args.qty
        if qty is None:
            min_qty_for_notional = symbol_info.min_notional / max(best_ask, 1e-12)
            qty = max(symbol_info.step_size, _round_up_to_step(min_qty_for_notional, symbol_info.step_size))
        price = best_bid if args.side == "BUY" else best_ask

        logger.info(
            "Placing %s %s %s @ %.8f on %s",
            args.side,
            qty,
            symbol_info.symbol,
            price,
            "testnet" if args.testnet else "mainnet",
        )
        result = execution_client.place_limit_order(
            coin=symbol_info.symbol,
            is_buy=args.side == "BUY",
            size=qty,
            price=price,
            tif="Alo",
            reduce_only=False,
        )
        if not result.success or result.oid is None:
            raise RuntimeError(f"Order failed: {result.error}")

        logger.info("Order accepted oid=%s status=%s", result.oid, result.status)
        cancel_result = execution_client.cancel_order(coin=symbol_info.symbol, oid=result.oid)
        if not cancel_result.success:
            raise RuntimeError(f"Cancel failed: {cancel_result.error}")
        logger.info("Order canceled oid=%s", cancel_result.oid)
        return 0
    finally:
        execution_client.close()
        rest_client.close()


if __name__ == "__main__":
    raise SystemExit(main())
