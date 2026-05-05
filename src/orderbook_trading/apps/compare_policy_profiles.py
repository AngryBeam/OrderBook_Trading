"""Compare baseline decision policy outputs against venue-profiled outputs."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Callable

from orderbook_trading.analysis.entry_edge_analysis import (
    FeeSchedule,
    PolicyFeatureSummary,
    analyze_policy_from_features,
    analyze_policy_from_market,
)
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.config_overrides import apply_config_overrides, parse_overrides, parse_profile_overrides
from orderbook_trading.strategy.profiles import apply_strategy_profile


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare baseline policy outputs against venue-profiled outputs")
    parser.add_argument("manifest", help="Baseline manifest.json path")
    parser.add_argument("--output", help="Optional JSON output path")
    parser.add_argument(
        "--mode",
        choices=("features", "market"),
        default="features",
        help="Use fast feature-stream recomputation or full market replay",
    )
    parser.add_argument(
        "--before-profiled",
        action="store_true",
        help="Apply venue profile to the before side as well, so after compares profiled current policy vs profiled+override variant",
    )
    parser.add_argument(
        "--progress",
        action="store_true",
        help="Print per-dataset progress and flush partial output after each dataset",
    )
    parser.add_argument(
        "--override",
        action="append",
        default=[],
        help="Global config override applied after profile resolution, format field=value",
    )
    parser.add_argument(
        "--profile-override",
        action="append",
        default=[],
        help="Profile-specific override applied after profile resolution, format profile.field=value",
    )
    return parser


def build_base_strategy_cfg(dataset: dict) -> StrategyConfig:
    return StrategyConfig(
        symbol=str(dataset["symbol"]),
        tick_size=float(dataset["tick_size"]),
        maker_fee_bps=float(dataset["maker_fee_bps"]),
        taker_fee_bps=float(dataset["taker_fee_bps"]),
    )


def summarize_policy(summary: PolicyFeatureSummary) -> dict:
    entry_summary = summary.entry_summary
    return {
        "strategy_profile": "default",
        "evaluations": summary.evaluations,
        "action_counts": summary.action_counts,
        "regime_counts": summary.regime_counts,
        "entry_count": entry_summary.entry_count,
        "entry_actions": entry_summary.action_counts,
        "expected_net_ticks": entry_summary.avg_expected_net_ticks,
        "net_positive_rate": entry_summary.net_positive_rate,
        "median_spread_ticks": entry_summary.median_spread_ticks,
        "mean_spread_ticks": entry_summary.mean_spread_ticks,
        "max_score_long": summary.max_score_long,
        "max_score_short": summary.max_score_short,
    }


def _run_summary(*, dataset: dict, cfg: StrategyConfig, mode: str) -> PolicyFeatureSummary:
    analyzer: Callable[..., PolicyFeatureSummary]
    if mode == "market":
        analyzer = analyze_policy_from_market
    else:
        analyzer = analyze_policy_from_features
    return analyzer(
        record_dir=dataset["record_dir"],
        cfg=cfg,
        fee_schedule=FeeSchedule(
            maker_fee_bps=float(dataset["maker_fee_bps"]),
            taker_fee_bps=float(dataset["taker_fee_bps"]),
        ),
    )

def main() -> int:
    args = build_parser().parse_args()
    manifest_path = Path(args.manifest).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    global_overrides = parse_overrides(args.override)
    profile_overrides = parse_profile_overrides(args.profile_override)

    datasets_report: list[dict] = []
    for dataset in manifest.get("datasets", []):
        if args.progress:
            print(
                json.dumps(
                    {
                        "event": "dataset_start",
                        "label": dataset["label"],
                        "symbol": dataset["symbol"],
                        "venue": dataset["venue"],
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
        base_cfg = build_base_strategy_cfg(dataset)
        before_cfg = apply_strategy_profile(base_cfg, venue=str(dataset["venue"])) if args.before_profiled else base_cfg
        profiled_cfg = apply_config_overrides(
            apply_strategy_profile(base_cfg, venue=str(dataset["venue"])),
            global_overrides=global_overrides,
            profile_overrides=profile_overrides,
        )
        before_start = time.perf_counter()
        before = _run_summary(dataset=dataset, cfg=before_cfg, mode=args.mode)
        before_elapsed = round(time.perf_counter() - before_start, 3)
        if args.progress:
            print(
                json.dumps(
                    {
                        "event": "dataset_before_done",
                        "label": dataset["label"],
                        "symbol": dataset["symbol"],
                        "venue": dataset["venue"],
                        "seconds_before": before_elapsed,
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
        after_start = time.perf_counter()
        after = _run_summary(dataset=dataset, cfg=profiled_cfg, mode=args.mode)
        after_elapsed = round(time.perf_counter() - after_start, 3)
        if args.progress:
            print(
                json.dumps(
                    {
                        "event": "dataset_after_done",
                        "label": dataset["label"],
                        "symbol": dataset["symbol"],
                        "venue": dataset["venue"],
                        "seconds_after": after_elapsed,
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
        before_summary = summarize_policy(before)
        after_summary = summarize_policy(after)
        before_summary["strategy_profile"] = before_cfg.strategy_profile
        after_summary["strategy_profile"] = profiled_cfg.strategy_profile
        after_summary["applied_overrides"] = {
            **global_overrides,
            **profile_overrides.get(profiled_cfg.strategy_profile, {}),
        }
        datasets_report.append(
            {
                "label": dataset["label"],
                "symbol": dataset["symbol"],
                "venue": dataset["venue"],
                "record_dir": dataset["record_dir"],
                "seconds_before": before_elapsed,
                "seconds_after": after_elapsed,
                "before": before_summary,
                "after": after_summary,
                "delta": {
                    "entry_count": after_summary["entry_count"] - before_summary["entry_count"],
                    "no_trade": int(after_summary["action_counts"].get("NO_TRADE", 0)) - int(before_summary["action_counts"].get("NO_TRADE", 0)),
                    "illiquid": int(after_summary["regime_counts"].get("ILLIQUID", 0)) - int(before_summary["regime_counts"].get("ILLIQUID", 0)),
                    "expected_net_1000ms": float(after_summary["expected_net_ticks"][1000]) - float(before_summary["expected_net_ticks"][1000]),
                    "expected_net_2000ms": float(after_summary["expected_net_ticks"][2000]) - float(before_summary["expected_net_ticks"][2000]),
                },
            }
        )
        report = {
            "manifest": str(manifest_path),
            "dataset_count": len(datasets_report),
            "mode": args.mode,
            "before_profiled": args.before_profiled,
            "global_overrides": global_overrides,
            "profile_overrides": profile_overrides,
            "datasets": datasets_report,
        }
        if args.output:
            output_path = Path(args.output).resolve()
            output_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        if args.progress:
            print(
                json.dumps(
                    {
                        "event": "dataset_done",
                        "label": dataset["label"],
                        "symbol": dataset["symbol"],
                        "venue": dataset["venue"],
                        "seconds_before": before_elapsed,
                        "seconds_after": after_elapsed,
                        "delta_entry_count": datasets_report[-1]["delta"]["entry_count"],
                        "delta_no_trade": datasets_report[-1]["delta"]["no_trade"],
                        "delta_illiquid": datasets_report[-1]["delta"]["illiquid"],
                        "delta_expected_net_1000ms": datasets_report[-1]["delta"]["expected_net_1000ms"],
                        "delta_expected_net_2000ms": datasets_report[-1]["delta"]["expected_net_2000ms"],
                    },
                    sort_keys=True,
                ),
                flush=True,
            )

    report = {
        "manifest": str(manifest_path),
        "dataset_count": len(datasets_report),
        "mode": args.mode,
        "before_profiled": args.before_profiled,
        "global_overrides": global_overrides,
        "profile_overrides": profile_overrides,
        "datasets": datasets_report,
    }
    if args.output:
        output_path = Path(args.output).resolve()
        output_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
