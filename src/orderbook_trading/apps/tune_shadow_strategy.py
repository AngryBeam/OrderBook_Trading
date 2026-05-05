"""Run a parameter sweep over a shadow recording using replay outputs."""

from __future__ import annotations

import argparse
import json

from orderbook_trading.analysis.shadow_analysis import sweep_strategy_configs
from orderbook_trading.replay.replay_engine import ReplayConfig
from orderbook_trading.settings import StrategyConfig


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Sweep strategy thresholds over a shadow recording")
    parser.add_argument("path", help="Recording directory")
    parser.add_argument("--symbol", default="BTC", help="Strategy symbol")
    parser.add_argument("--tick-size", type=float, default=1.0, help="Tick size used for markout ticks")
    parser.add_argument("--min-entries", type=int, default=10, help="Minimum entries required for a candidate")
    parser.add_argument("--top-n", type=int, default=10, help="How many ranked candidates to print")
    parser.add_argument("--latency-ms", type=int, default=0, help="Extra replay latency to inject")
    parser.add_argument("--maker-fee-bps", type=float, default=1.44, help="Maker fee or rebate in bps")
    parser.add_argument("--taker-fee-bps", type=float, default=1.44, help="Taker fee in bps")
    parser.add_argument("--aggressive-slippage-ticks", type=float, default=0.0, help="Extra taker slippage in ticks")
    parser.add_argument("--passive-entry-score", default="1.2,1.35,1.5", help="CSV candidate values")
    parser.add_argument("--aggressive-entry-score", default="1.4,1.6,1.8,2.0", help="CSV candidate values")
    parser.add_argument("--imbalance-trigger", default="0.12,0.16,0.2", help="CSV candidate values")
    parser.add_argument("--microprice-skew-trigger-ticks", default="0.08,0.1,0.12", help="CSV candidate values")
    parser.add_argument("--avi-trigger", default="0.05,0.1,0.15", help="CSV candidate values")
    parser.add_argument("--max-spread-ticks", default="1.0,2.0", help="CSV candidate values")
    return parser


def _csv_floats(raw: str) -> list[float]:
    return [float(item.strip()) for item in raw.split(",") if item.strip()]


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
    base_cfg = build_strategy_cfg(args)
    candidates = {
        "passive_entry_score": _csv_floats(args.passive_entry_score),
        "aggressive_entry_score": _csv_floats(args.aggressive_entry_score),
        "imbalance_trigger": _csv_floats(args.imbalance_trigger),
        "microprice_skew_trigger_ticks": _csv_floats(args.microprice_skew_trigger_ticks),
        "avi_trigger": _csv_floats(args.avi_trigger),
        "max_spread_ticks": _csv_floats(args.max_spread_ticks),
    }
    replay_cfg = ReplayConfig(
        latency_ms=args.latency_ms,
        maker_fee_bps=args.maker_fee_bps,
        taker_fee_bps=args.taker_fee_bps,
        aggressive_slippage_ticks=args.aggressive_slippage_ticks,
    )
    ranked = sweep_strategy_configs(
        path=args.path,
        base_cfg=base_cfg,
        candidate_values=candidates,
        min_entries=args.min_entries,
        replay_cfg=replay_cfg,
    )
    output = {
        "tested_candidates": len(ranked),
        "top": [
            {
                "objective": item.objective,
                "entry_count": item.entry_count,
                "avg_net_500ms": item.avg_net_500ms,
                "avg_net_1000ms": item.avg_net_1000ms,
                "avg_raw_500ms": item.avg_raw_500ms,
                "avg_raw_1000ms": item.avg_raw_1000ms,
                "config": item.config,
            }
            for item in ranked[: args.top_n]
        ],
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
