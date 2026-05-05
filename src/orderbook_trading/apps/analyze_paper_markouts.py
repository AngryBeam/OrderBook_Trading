"""Analyze post-fill markouts from paper trading recordings."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from orderbook_trading.analysis.entry_edge_analysis import manifest_symbol_name
from orderbook_trading.analysis.paper_fill_markout import analyze_paper_fill_markouts
from orderbook_trading.apps.aggregate_shadow_runs import parse_markout_horizons


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze post-fill markouts from one or more paper run directories")
    parser.add_argument("paths", nargs="+", help="Paper run directories containing manifest.json")
    parser.add_argument(
        "--markout-horizons",
        default="100ms,500ms,1s,2s,3s,5s,10s,30s,60s,120s,300s",
        help="Comma-separated horizons. Bare integers are treated as seconds.",
    )
    return parser


def load_manifest(path: Path) -> dict:
    manifest_path = path / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def main() -> int:
    args = build_parser().parse_args()
    horizons_ms = parse_markout_horizons(args.markout_horizons)
    rows: list[dict] = []

    for raw_path in args.paths:
        run_dir = Path(raw_path).resolve()
        manifest = load_manifest(run_dir)
        venue = str(manifest.get("venue") or "hyperliquid")
        for symbol_info in manifest.get("symbols", []):
            symbol = manifest_symbol_name(symbol_info)
            record_dir = symbol_info.get("record_dir")
            tick_size = float(symbol_info.get("tick_size") or 0.0)
            if not record_dir or tick_size <= 0:
                continue
            summary = analyze_paper_fill_markouts(
                record_dir=record_dir,
                symbol=symbol,
                tick_size=tick_size,
                markout_horizons_ms=horizons_ms,
            )
            rows.append(
                {
                    **summary.as_dict(),
                    "venue": venue,
                    "run_dir": str(run_dir),
                    "record_dir": str(record_dir),
                    "tick_size": tick_size,
                }
            )

    rows.sort(key=lambda item: (int(item["entry_fill_count"]), float(item["avg_net_ticks"].get(1_000, 0.0))), reverse=True)
    print(
        json.dumps(
            {
                "markout_horizons_ms": list(horizons_ms),
                "symbols": rows,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

