"""Analyze a mainnet shadow recording for score buckets and markouts."""

from __future__ import annotations

import argparse
import json

from orderbook_trading.analysis.shadow_analysis import compute_score_bucket_analysis, summarize_replay
from orderbook_trading.replay.replay_engine import ReplayConfig, ReplayEngine
from orderbook_trading.settings import StrategyConfig


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze a shadow recording with replay-derived markouts")
    parser.add_argument("path", help="Recording directory")
    parser.add_argument("--symbol", default="BTC", help="Strategy symbol")
    parser.add_argument("--tick-size", type=float, default=1.0, help="Tick size used for markout ticks")
    parser.add_argument("--latency-ms", type=int, default=0, help="Extra replay latency to inject")
    parser.add_argument("--maker-fee-bps", type=float, default=0.0, help="Maker fee or rebate in bps")
    parser.add_argument("--taker-fee-bps", type=float, default=0.0, help="Taker fee in bps")
    parser.add_argument("--aggressive-slippage-ticks", type=float, default=0.0, help="Extra taker slippage in ticks")
    return parser


def build_strategy_cfg(args: argparse.Namespace) -> StrategyConfig:
    return StrategyConfig(
        symbol=args.symbol,
        tick_size=args.tick_size,
        maker_fee_bps=args.maker_fee_bps,
        taker_fee_bps=args.taker_fee_bps,
        aggressive_slippage_ticks=args.aggressive_slippage_ticks,
    )


def main() -> int:
    args = build_parser().parse_args()
    cfg = build_strategy_cfg(args)
    replay_cfg = ReplayConfig(
        latency_ms=args.latency_ms,
        maker_fee_bps=args.maker_fee_bps,
        taker_fee_bps=args.taker_fee_bps,
        aggressive_slippage_ticks=args.aggressive_slippage_ticks,
    )
    result = ReplayEngine(cfg, replay_cfg).run(args.path)
    report = {
        "replay": summarize_replay(result),
        "score_buckets": compute_score_bucket_analysis(result, cfg),
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
