"""Aggregate replay results across one or more stopped shadow runs by symbol."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from orderbook_trading.analysis.shadow_analysis import combine_replay_results, summarize_replay
from orderbook_trading.apps.aggregate_shadow_runs import (
    load_manifest,
    parse_markout_horizons,
    resolved_fee_schedule,
    venue_name,
)
from orderbook_trading.analysis.entry_edge_analysis import manifest_symbol_name
from orderbook_trading.replay.replay_engine import ReplayConfig, ReplayEngine
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.profiles import apply_strategy_profile


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Aggregate replay outputs across one or more shadow run directories by symbol")
    parser.add_argument("paths", nargs="+", help="Run directories containing manifest.json")
    parser.add_argument("--binance-maker-fee-bps", type=float, help="Override Binance maker fee bps")
    parser.add_argument("--binance-taker-fee-bps", type=float, help="Override Binance taker fee bps")
    parser.add_argument("--hyperliquid-maker-fee-bps", type=float, help="Override Hyperliquid maker fee bps")
    parser.add_argument("--hyperliquid-taker-fee-bps", type=float, help="Override Hyperliquid taker fee bps")
    parser.add_argument("--latency-ms", type=int, default=0, help="Extra replay latency to inject")
    parser.add_argument("--aggressive-slippage-ticks", type=float, default=0.0, help="Extra taker slippage in ticks")
    parser.add_argument("--passive-fill-horizon-ms", type=int, default=2_000, help="Maximum passive fill delay to treat as filled")
    parser.add_argument(
        "--no-passive-fill-probability-weight",
        action="store_true",
        help="Do not weight passive entries by the replay fill probability estimate",
    )
    parser.add_argument(
        "--markout-horizons",
        default="",
        help="Comma-separated horizons such as '100ms,500ms,1s,2s'. Bare integers are treated as seconds.",
    )
    parser.add_argument("--min-entries", type=int, default=5, help="Minimum entry count for the short ranking")
    return parser


def _build_cfg(
    *,
    venue: str,
    symbol: str,
    tick_size: float,
    maker_fee_bps: float,
    taker_fee_bps: float,
    aggressive_slippage_ticks: float,
) -> StrategyConfig:
    return apply_strategy_profile(
        StrategyConfig(
            symbol=symbol,
            tick_size=tick_size,
            maker_fee_bps=maker_fee_bps,
            taker_fee_bps=taker_fee_bps,
            aggressive_slippage_ticks=aggressive_slippage_ticks,
        ),
        venue=venue,
    )


def main() -> int:
    args = build_parser().parse_args()
    markout_horizons_ms = parse_markout_horizons(args.markout_horizons)
    grouped: dict[tuple[str, str], dict] = defaultdict(lambda: {"record_dirs": [], "run_dirs": [], "tick_size": None, "maker_fee_bps": 0.0, "taker_fee_bps": 0.0})

    for raw_path in args.paths:
        run_dir = Path(raw_path).resolve()
        manifest = load_manifest(run_dir)
        venue = venue_name(manifest)
        for symbol_info in manifest.get("symbols", []):
            symbol = manifest_symbol_name(symbol_info)
            fee_schedule = resolved_fee_schedule(manifest, symbol_info, args)
            key = (venue, symbol)
            group = grouped[key]
            group["record_dirs"].append(symbol_info["record_dir"])
            group["run_dirs"].append(str(run_dir))
            group["tick_size"] = float(symbol_info["tick_size"])
            group["maker_fee_bps"] = fee_schedule.maker_fee_bps
            group["taker_fee_bps"] = fee_schedule.taker_fee_bps

    aggregated_rows: list[dict] = []
    for (venue, symbol), group in grouped.items():
        cfg = _build_cfg(
            venue=venue,
            symbol=symbol,
            tick_size=float(group["tick_size"]),
            maker_fee_bps=float(group["maker_fee_bps"]),
            taker_fee_bps=float(group["taker_fee_bps"]),
            aggressive_slippage_ticks=args.aggressive_slippage_ticks,
        )
        replay_cfg = ReplayConfig(
            latency_ms=args.latency_ms,
            maker_fee_bps=float(group["maker_fee_bps"]),
            taker_fee_bps=float(group["taker_fee_bps"]),
            aggressive_slippage_ticks=args.aggressive_slippage_ticks,
            passive_fill_horizon_ms=args.passive_fill_horizon_ms,
            passive_fill_probability_weight=not args.no_passive_fill_probability_weight,
            markout_horizons_ms=markout_horizons_ms,
        )
        combined = combine_replay_results(
            [ReplayEngine(cfg, replay_cfg).run(record_dir) for record_dir in group["record_dirs"]]
        )
        replay = summarize_replay(combined)
        aggregated_rows.append(
            {
                "venue": venue,
                "symbol": symbol,
                "generation_count": len(group["run_dirs"]),
                "run_dirs": group["run_dirs"],
                "record_dirs": group["record_dirs"],
                "tick_size": float(group["tick_size"]),
                "maker_fee_bps": float(group["maker_fee_bps"]),
                "taker_fee_bps": float(group["taker_fee_bps"]),
                "max_score_long": max((trace.score_long for trace in combined.traces), default=0.0),
                "max_score_short": max((trace.score_short for trace in combined.traces), default=0.0),
                "replay": replay,
            }
        )

    aggregated_rows.sort(
        key=lambda item: (
            float(item["replay"]["summary"]["expected_net_markouts_ticks"].get(markout_horizons_ms[0], 0.0)),
            int(item["replay"]["entry_count"]),
            float(item["replay"]["summary"]["expected_net_markouts_ticks"].get(markout_horizons_ms[1] if len(markout_horizons_ms) > 1 else markout_horizons_ms[0], 0.0)),
        ),
        reverse=True,
    )
    report = {
        "markout_horizons_ms": list(markout_horizons_ms),
        "aggregated_ranked_min_entries": [
            row
            for row in aggregated_rows
            if int(row["replay"]["entry_count"]) >= args.min_entries
        ],
        "aggregated_ranked_all": aggregated_rows,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
