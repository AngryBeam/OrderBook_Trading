"""Aggregate multiple shadow runs by symbol across restarted generations."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from orderbook_trading.analysis.entry_edge_analysis import (
    DEFAULT_MARKOUT_HORIZONS_MS,
    FeeSchedule,
    analyze_entry_edges_many,
    manifest_symbol_name,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Aggregate one or more shadow run directories by symbol")
    parser.add_argument("paths", nargs="+", help="Run directories containing manifest.json")
    parser.add_argument("--binance-maker-fee-bps", type=float, help="Override Binance maker fee bps")
    parser.add_argument("--binance-taker-fee-bps", type=float, help="Override Binance taker fee bps")
    parser.add_argument("--hyperliquid-maker-fee-bps", type=float, help="Override Hyperliquid maker fee bps")
    parser.add_argument("--hyperliquid-taker-fee-bps", type=float, help="Override Hyperliquid taker fee bps")
    parser.add_argument("--aggressive-slippage-ticks", type=float, default=0.0, help="Extra taker slippage for aggressive entries")
    parser.add_argument("--passive-fill-horizon-ms", type=int, default=2_000, help="Maximum passive fill delay to treat as filled")
    parser.add_argument(
        "--no-passive-fill-probability-weight",
        action="store_true",
        help="Do not weight passive entries by the recorded fill probability estimate",
    )
    parser.add_argument(
        "--markout-horizons",
        default="",
        help="Comma-separated horizons such as '100ms,500ms,1s,2s'. Bare integers are treated as seconds.",
    )
    parser.add_argument("--min-entries", type=int, default=5, help="Minimum entry count for the short aggregated ranking")
    return parser


def parse_markout_horizons(raw: str) -> tuple[int, ...]:
    text = str(raw or "").strip()
    if not text:
        return DEFAULT_MARKOUT_HORIZONS_MS

    horizons: list[int] = []
    for token in text.split(","):
        item = token.strip().lower()
        if not item:
            continue
        if item.endswith("ms"):
            value_ms = int(float(item[:-2]))
        elif item.endswith("s"):
            value_ms = int(float(item[:-1]) * 1_000)
        else:
            value_ms = int(float(item) * 1_000)
        if value_ms <= 0:
            raise ValueError(f"markout horizon must be positive: {token!r}")
        horizons.append(value_ms)

    if not horizons:
        raise ValueError("at least one markout horizon is required")
    return tuple(sorted(set(horizons)))


def sort_markout_key(item: dict, *, horizons_ms: tuple[int, ...]) -> tuple[float, int, float]:
    first = horizons_ms[0]
    second = horizons_ms[1] if len(horizons_ms) > 1 else first
    return (
        float(item["avg_expected_net_ticks"].get(first, 0.0)),
        int(item["entry_count"]),
        float(item["avg_expected_net_ticks"].get(second, 0.0)),
    )


def load_manifest(path: Path) -> dict:
    manifest_path = path / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def venue_name(manifest: dict) -> str:
    venue = str(manifest.get("venue") or "").strip()
    if venue:
        return venue
    return "hyperliquid"


def resolved_fee_schedule(manifest: dict, symbol_info: dict, args: argparse.Namespace) -> FeeSchedule:
    venue = venue_name(manifest)
    maker_fee_bps = float(symbol_info.get("maker_fee_bps", 0.0) or 0.0)
    taker_fee_bps = float(symbol_info.get("taker_fee_bps", 0.0) or 0.0)
    if venue == "binance_usdm":
        if args.binance_maker_fee_bps is not None:
            maker_fee_bps = args.binance_maker_fee_bps
        if args.binance_taker_fee_bps is not None:
            taker_fee_bps = args.binance_taker_fee_bps
    else:
        if args.hyperliquid_maker_fee_bps is not None:
            maker_fee_bps = args.hyperliquid_maker_fee_bps
        if args.hyperliquid_taker_fee_bps is not None:
            taker_fee_bps = args.hyperliquid_taker_fee_bps
    return FeeSchedule(maker_fee_bps=maker_fee_bps, taker_fee_bps=taker_fee_bps)


def main() -> int:
    args = build_parser().parse_args()
    markout_horizons_ms = parse_markout_horizons(args.markout_horizons)
    grouped: dict[tuple[str, str], dict] = defaultdict(lambda: {"record_dirs": [], "run_dirs": [], "tick_size": None, "fee_schedule": None})

    for raw_path in args.paths:
        run_dir = Path(raw_path).resolve()
        manifest = load_manifest(run_dir)
        venue = venue_name(manifest)
        for symbol_info in manifest.get("symbols", []):
            symbol = manifest_symbol_name(symbol_info)
            key = (venue, symbol)
            group = grouped[key]
            group["record_dirs"].append(symbol_info["record_dir"])
            group["run_dirs"].append(str(run_dir))
            group["tick_size"] = float(symbol_info["tick_size"])
            group["fee_schedule"] = resolved_fee_schedule(manifest, symbol_info, args)

    aggregated_rows: list[dict] = []
    for (venue, symbol), group in grouped.items():
        summary = analyze_entry_edges_many(
            record_dirs=group["record_dirs"],
            symbol=symbol,
            tick_size=float(group["tick_size"]),
            fee_schedule=group["fee_schedule"],
            aggressive_slippage_ticks=args.aggressive_slippage_ticks,
            markout_horizons_ms=markout_horizons_ms,
            passive_fill_horizon_ms=args.passive_fill_horizon_ms,
            passive_fill_probability_weight=not args.no_passive_fill_probability_weight,
        )
        aggregated_rows.append(
            {
                **summary.as_dict(),
                "venue": venue,
                "run_dirs": group["run_dirs"],
                "record_dirs": group["record_dirs"],
                "generation_count": len(group["run_dirs"]),
                "maker_fee_bps": group["fee_schedule"].maker_fee_bps,
                "taker_fee_bps": group["fee_schedule"].taker_fee_bps,
            }
        )

    aggregated_rows.sort(
        key=lambda item: sort_markout_key(item, horizons_ms=markout_horizons_ms),
        reverse=True,
    )
    report = {
        "markout_horizons_ms": list(markout_horizons_ms),
        "aggregated_ranked_min_entries": [
            row
            for row in aggregated_rows
            if int(row["entry_count"]) >= args.min_entries
        ],
        "aggregated_ranked_all": aggregated_rows,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
