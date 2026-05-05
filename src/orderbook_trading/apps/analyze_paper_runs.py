"""Summarize paper run funnels, order lifetimes, trades, and optional markouts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from orderbook_trading.analysis.paper_run_report import build_paper_run_report
from orderbook_trading.apps.aggregate_shadow_runs import parse_markout_horizons


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze paper run execution funnel and trade outcomes")
    parser.add_argument("paths", nargs="+", help="Paper run directories containing manifest.json")
    parser.add_argument(
        "--markout-horizons",
        default="",
        help="Optional comma-separated horizons. Bare integers are treated as seconds.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    horizons_ms = parse_markout_horizons(args.markout_horizons) if args.markout_horizons else ()
    reports = [
        build_paper_run_report(run_dir=Path(path).resolve(), markout_horizons_ms=horizons_ms)
        for path in args.paths
    ]
    print(json.dumps({"runs": reports}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
