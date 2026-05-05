"""Analyze a multi-symbol shadow run directory and rank symbols by raw and executable edge."""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass
from pathlib import Path

from orderbook_trading.analysis.shadow_analysis import compute_score_bucket_analysis, summarize_replay
from orderbook_trading.replay.replay_engine import ReplayConfig, ReplayEngine
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.profiles import apply_strategy_profile


EDGE_BUCKETS = ("1.0-1.2", "1.2-1.5", "1.5-2.0", ">=2.0")


@dataclass(frozen=True)
class FeeScenario:
    name: str
    maker_fee_bps: float
    taker_fee_bps: float


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze a multi-symbol shadow run directory")
    parser.add_argument("path", help="Run directory containing manifest.json and per-symbol recordings")
    parser.add_argument(
        "--scenarios",
        nargs="+",
        default=["actual", "maker_zero", "all_zero"],
        help="Fee scenarios to compute: actual, maker_zero, all_zero",
    )
    parser.add_argument("--latency-ms", type=int, default=0, help="Extra replay latency to inject")
    parser.add_argument("--aggressive-slippage-ticks", type=float, default=0.0, help="Extra taker slippage in ticks")
    return parser


def load_manifest(path: Path) -> dict:
    manifest_path = path / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def build_scenarios(names: list[str], *, maker_fee_bps: float, taker_fee_bps: float) -> list[FeeScenario]:
    scenarios: list[FeeScenario] = []
    for name in names:
        if name == "actual":
            scenarios.append(FeeScenario(name="actual", maker_fee_bps=maker_fee_bps, taker_fee_bps=taker_fee_bps))
        elif name == "maker_zero":
            scenarios.append(FeeScenario(name="maker_zero", maker_fee_bps=0.0, taker_fee_bps=taker_fee_bps))
        elif name == "all_zero":
            scenarios.append(FeeScenario(name="all_zero", maker_fee_bps=0.0, taker_fee_bps=0.0))
        else:
            raise ValueError(f"Unknown scenario: {name}")
    return scenarios


def summarize_market_stats(record_dir: Path) -> dict:
    features_path = record_dir / "features.ndjson"
    mids: list[float] = []
    spreads: list[float] = []
    if features_path.exists():
        with features_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                mid = row.get("mid")
                spread_ticks = row.get("spread_ticks")
                if mid is not None:
                    mids.append(float(mid))
                if spread_ticks is not None:
                    spreads.append(float(spread_ticks))
    spread_thresholds = (1.0, 2.0, 4.0, 6.0, 10.0)
    return {
        "mid": {
            "count": len(mids),
            "median": statistics.median(mids) if mids else 0.0,
            "mean": statistics.fmean(mids) if mids else 0.0,
        },
        "spread_ticks": {
            "count": len(spreads),
            "median": statistics.median(spreads) if spreads else 0.0,
            "mean": statistics.fmean(spreads) if spreads else 0.0,
            **{
                f"pct_le_{int(threshold) if float(threshold).is_integer() else str(threshold).replace('.', '_')}": (
                    sum(1 for spread in spreads if spread <= threshold) / len(spreads)
                    if spreads
                    else 0.0
                )
                for threshold in spread_thresholds
            },
        },
    }


def summarize_best_raw_edge(score_buckets: dict) -> dict:
    def best_for_side(side: str) -> dict:
        best_label = None
        best_value = float("-inf")
        best_positive_rate = 0.0
        for label in EDGE_BUCKETS:
            bucket = score_buckets[side][label]
            value = float(bucket["avg_1000ms_ticks"])
            if value > best_value:
                best_value = value
                best_label = label
                best_positive_rate = float(bucket["positive_rate_1000ms"])
        return {
            "bucket": best_label,
            "avg_1000ms_ticks": 0.0 if best_value == float("-inf") else best_value,
            "positive_rate_1000ms": best_positive_rate,
        }

    long_best = best_for_side("long")
    short_best = best_for_side("short")
    best_side = "long" if long_best["avg_1000ms_ticks"] >= short_best["avg_1000ms_ticks"] else "short"
    return {
        "long": long_best,
        "short": short_best,
        "best_side": best_side,
        "best_avg_1000ms_ticks": max(long_best["avg_1000ms_ticks"], short_best["avg_1000ms_ticks"]),
    }


def build_strategy_cfg(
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


def scenario_report(
    *,
    venue: str,
    record_dir: Path,
    symbol: str,
    tick_size: float,
    maker_fee_bps: float,
    taker_fee_bps: float,
    latency_ms: int,
    aggressive_slippage_ticks: float,
) -> dict:
    cfg = build_strategy_cfg(
        venue=venue,
        symbol=symbol,
        tick_size=tick_size,
        maker_fee_bps=maker_fee_bps,
        taker_fee_bps=taker_fee_bps,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
    )
    replay_cfg = ReplayConfig(
        latency_ms=latency_ms,
        maker_fee_bps=maker_fee_bps,
        taker_fee_bps=taker_fee_bps,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
    )
    result = ReplayEngine(cfg, replay_cfg).run(record_dir)
    summary = summarize_replay(result)
    best_net_1000ms = max(
        (float(item["avg_net_1000ms"]) for item in summary["entry_markouts"].values()),
        default=0.0,
    )
    return {
        "maker_fee_bps": maker_fee_bps,
        "taker_fee_bps": taker_fee_bps,
        "entry_count": summary["entry_count"],
        "action_counts": summary["action_counts"],
        "entry_markouts": summary["entry_markouts"],
        "best_net_1000ms": best_net_1000ms,
    }


def ranking_rows(symbol_reports: list[dict], *, raw: bool = False, scenario_name: str | None = None) -> list[dict]:
    if raw:
        rows = [
            {
                "symbol": item["symbol"],
                "best_side": item["raw_edge"]["best_side"],
                "best_avg_1000ms_ticks": item["raw_edge"]["best_avg_1000ms_ticks"],
                "median_spread_ticks": item["market_stats"]["spread_ticks"]["median"],
                "median_mid": item["market_stats"]["mid"]["median"],
            }
            for item in symbol_reports
        ]
        return sorted(rows, key=lambda row: row["best_avg_1000ms_ticks"], reverse=True)

    assert scenario_name is not None
    rows = [
        {
            "symbol": item["symbol"],
            "entry_count": item["scenarios"][scenario_name]["entry_count"],
            "best_net_1000ms": item["scenarios"][scenario_name]["best_net_1000ms"],
        }
        for item in symbol_reports
    ]
    return sorted(rows, key=lambda row: (row["entry_count"], row["best_net_1000ms"]), reverse=True)


def manifest_symbol_name(symbol_info: dict) -> str:
    symbol = symbol_info.get("coin", symbol_info.get("symbol"))
    if symbol is None:
        raise KeyError("Manifest symbol entry is missing both 'coin' and 'symbol'")
    return str(symbol)


def main() -> int:
    args = build_parser().parse_args()
    run_dir = Path(args.path).resolve()
    manifest = load_manifest(run_dir)
    symbol_reports: list[dict] = []

    for symbol_info in manifest.get("symbols", []):
        symbol = manifest_symbol_name(symbol_info)
        record_dir = Path(symbol_info["record_dir"])
        actual_cfg = build_strategy_cfg(
            venue=manifest.get("venue", "hyperliquid"),
            symbol=symbol,
            tick_size=float(symbol_info["tick_size"]),
            maker_fee_bps=float(symbol_info.get("maker_fee_bps", 0.0) or 0.0),
            taker_fee_bps=float(symbol_info.get("taker_fee_bps", 0.0) or 0.0),
            aggressive_slippage_ticks=args.aggressive_slippage_ticks,
        )
        actual_replay_cfg = ReplayConfig(
            latency_ms=args.latency_ms,
            maker_fee_bps=actual_cfg.maker_fee_bps,
            taker_fee_bps=actual_cfg.taker_fee_bps,
            aggressive_slippage_ticks=args.aggressive_slippage_ticks,
        )
        actual_result = ReplayEngine(actual_cfg, actual_replay_cfg).run(record_dir)
        score_buckets = compute_score_bucket_analysis(actual_result, actual_cfg)

        scenarios = {
            scenario.name: scenario_report(
                venue=manifest.get("venue", "hyperliquid"),
                record_dir=record_dir,
                symbol=symbol,
                tick_size=float(symbol_info["tick_size"]),
                maker_fee_bps=scenario.maker_fee_bps,
                taker_fee_bps=scenario.taker_fee_bps,
                latency_ms=args.latency_ms,
                aggressive_slippage_ticks=args.aggressive_slippage_ticks,
            )
            for scenario in build_scenarios(
                args.scenarios,
                maker_fee_bps=float(symbol_info.get("maker_fee_bps", 0.0) or 0.0),
                taker_fee_bps=float(symbol_info.get("taker_fee_bps", 0.0) or 0.0),
            )
        }

        symbol_reports.append(
            {
                "symbol": symbol,
                "record_dir": str(record_dir),
                "tick_size": float(symbol_info["tick_size"]),
                "maker_fee_bps": float(symbol_info.get("maker_fee_bps", 0.0) or 0.0),
                "taker_fee_bps": float(symbol_info.get("taker_fee_bps", 0.0) or 0.0),
                "market_stats": summarize_market_stats(record_dir),
                "raw_edge": summarize_best_raw_edge(score_buckets),
                "scenarios": scenarios,
            }
        )

    report = {
        "run_dir": str(run_dir),
        "started_at_utc": manifest.get("started_at_utc"),
        "testnet": manifest.get("testnet"),
        "symbols": symbol_reports,
        "rankings": {
            "raw_best_1000ms": ranking_rows(symbol_reports, raw=True),
            **{
                f"{scenario_name}_execution": ranking_rows(symbol_reports, scenario_name=scenario_name)
                for scenario_name in args.scenarios
            },
        },
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
