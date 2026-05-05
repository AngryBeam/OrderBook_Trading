"""Compare one or more stopped shadow runs and rank symbols by executable edge."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from orderbook_trading.analysis.entry_edge_analysis import FeeSchedule, analyze_entry_edges, manifest_symbol_name


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare one or more shadow run directories")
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
    parser.add_argument("--min-entries", type=int, default=5, help="Minimum entry count for the short combined ranking")
    return parser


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
    run_reports: list[dict] = []
    combined_rows: list[dict] = []

    for raw_path in args.paths:
        run_dir = Path(raw_path).resolve()
        manifest = load_manifest(run_dir)
        venue = venue_name(manifest)
        symbol_rows: list[dict] = []
        for symbol_info in manifest.get("symbols", []):
            fee_schedule = resolved_fee_schedule(manifest, symbol_info, args)
            summary = analyze_entry_edges(
                record_dir=symbol_info["record_dir"],
                symbol=manifest_symbol_name(symbol_info),
                tick_size=float(symbol_info["tick_size"]),
                fee_schedule=fee_schedule,
                aggressive_slippage_ticks=args.aggressive_slippage_ticks,
                passive_fill_horizon_ms=args.passive_fill_horizon_ms,
                passive_fill_probability_weight=not args.no_passive_fill_probability_weight,
            )
            row = {
                **summary.as_dict(),
                "maker_fee_bps": fee_schedule.maker_fee_bps,
                "taker_fee_bps": fee_schedule.taker_fee_bps,
            }
            symbol_rows.append(row)
            combined_rows.append({**row, "venue": venue, "run_dir": str(run_dir)})

        run_reports.append(
            {
                "venue": venue,
                "run_dir": str(run_dir),
                "ranked_by_expected_net_1000ms": sorted(
                    symbol_rows,
                    key=lambda item: (
                        float(item["avg_expected_net_ticks"][1_000]),
                        int(item["entry_count"]),
                        float(item["avg_expected_net_ticks"][2_000]),
                    ),
                    reverse=True,
                ),
            }
        )

    combined_ranked_all = sorted(
        combined_rows,
        key=lambda item: (
            float(item["avg_expected_net_ticks"][1_000]),
            int(item["entry_count"]),
            float(item["avg_expected_net_ticks"][2_000]),
        ),
        reverse=True,
    )
    report = {
        "runs": run_reports,
        "combined_ranked_min_entries": [
            row
            for row in combined_ranked_all
            if int(row["entry_count"]) >= args.min_entries
        ],
        "combined_ranked_all": combined_ranked_all,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
