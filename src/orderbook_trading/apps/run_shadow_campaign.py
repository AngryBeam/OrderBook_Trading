"""Run repeated mainnet shadow collection until replay evidence is sufficient."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from orderbook_trading.adapters.hyperliquid.gateway import HyperliquidGateway
from orderbook_trading.adapters.hyperliquid.rest import HyperliquidRestClient
from orderbook_trading.adapters.hyperliquid.rules import HyperliquidSymbolInfo, load_perp_symbol_info
from orderbook_trading.analysis.shadow_analysis import compute_score_bucket_analysis, summarize_replay, sweep_strategy_configs
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.replay.replay_engine import ReplayConfig, ReplayEngine
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.profiles import apply_strategy_profile
from orderbook_trading.strategy.strategy_engine import StrategyEngine


logger = logging.getLogger(__name__)


HIGH_SCORE_BUCKETS = ("1.2-1.5", "1.5-2.0", ">=2.0")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Collect and analyze shadow recordings until evidence is sufficient")
    parser.add_argument("--coin", required=True, help="Perp coin to monitor, for example BTC or xyz:CL")
    parser.add_argument("--slice-seconds", type=float, default=60.0, help="Seconds per recording slice")
    parser.add_argument("--max-slices", type=int, default=6, help="Maximum number of slices to collect")
    parser.add_argument("--target-traces", type=int, default=300, help="Minimum replay trace count to stop")
    parser.add_argument("--target-high-score-count", type=int, default=20, help="Minimum high-score observations on one side")
    parser.add_argument("--record-dir", required=True, help="Directory where NDJSON logs and reports are written")
    parser.add_argument("--print-every-ms", type=int, default=5_000, help="Console summary cadence during collection")
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    return parser


async def _collect_slice(*, symbol_info: HyperliquidSymbolInfo, cfg: StrategyConfig, duration: float, record_dir: Path, print_every_ms: int) -> None:
    rest_client = HyperliquidRestClient(testnet=False)
    recorder = Recorder(record_dir)
    engine = StrategyEngine(cfg)
    last_print_ts = 0

    def maybe_log_state() -> None:
        nonlocal last_print_ts
        evaluation = engine.last_evaluation
        if evaluation is None:
            return
        now_ms = evaluation.feature_snapshot.ts
        if now_ms - last_print_ts < print_every_ms:
            return
        last_print_ts = now_ms
        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        logger.info(
            "%s decision=%s regime=%s L=%.3f S=%.3f spread_ticks=%s",
            symbol_info.coin,
            decision.action,
            decision.regime,
            decision.score_long,
            decision.score_short,
            f"{feat.spread_ticks:.2f}" if feat.spread_ticks is not None else "n/a",
        )

    def handle_book_snapshot(snapshot: object) -> None:
        recorder.log_market_event("book_snapshot", snapshot)
        engine.on_book_snapshot(snapshot)
        if engine.last_evaluation is not None:
            recorder.log_feature_snapshot(engine.last_evaluation.feature_snapshot)
            recorder.log_decision(engine.last_evaluation.decision)
        maybe_log_state()

    def handle_trade(trade: object) -> None:
        recorder.log_market_event("trade", trade)
        engine.on_trade(trade)
        if engine.last_evaluation is not None:
            recorder.log_feature_snapshot(engine.last_evaluation.feature_snapshot)
            recorder.log_decision(engine.last_evaluation.decision)
        maybe_log_state()

    gateway = HyperliquidGateway(
        symbol=symbol_info.coin,
        on_book_snapshot=handle_book_snapshot,
        on_trade=handle_trade,
        on_error=lambda exc: logger.warning("%s gateway error: %s", symbol_info.coin, exc),
    )
    try:
        await gateway.start(include_trades=True)
        await asyncio.sleep(duration)
    finally:
        await gateway.stop()
        recorder.close()
        rest_client.close()


def _build_cfg(symbol_info: HyperliquidSymbolInfo) -> StrategyConfig:
    return apply_strategy_profile(
        StrategyConfig(
            symbol=symbol_info.coin,
            tick_size=symbol_info.tick_size,
            base_order_qty=symbol_info.step_size,
            maker_fee_bps=symbol_info.maker_fee_bps,
            taker_fee_bps=symbol_info.taker_fee_bps,
        ),
        venue="hyperliquid",
    )


def _build_replay_cfg(symbol_info: HyperliquidSymbolInfo) -> ReplayConfig:
    return ReplayConfig(
        maker_fee_bps=symbol_info.maker_fee_bps,
        taker_fee_bps=symbol_info.taker_fee_bps,
        aggressive_slippage_ticks=0.0,
    )


def _high_score_counts(bucket_report: dict) -> dict[str, int]:
    return {
        side: sum(int(bucket_report[side][label]["count"]) for label in HIGH_SCORE_BUCKETS)
        for side in ("long", "short")
    }


def _candidate_grid(symbol_info: HyperliquidSymbolInfo) -> dict[str, list[float]]:
    if ":" in symbol_info.coin:
        return {
            "passive_entry_score": [1.0, 1.2, 1.35, 1.5],
            "aggressive_entry_score": [1.2, 1.4, 1.6, 1.8],
            "imbalance_trigger": [0.08, 0.12, 0.16],
            "microprice_skew_trigger_ticks": [0.05, 0.08, 0.1],
            "avi_trigger": [0.05, 0.1],
            "max_spread_ticks": [4.0, 6.0, 8.0, 10.0, 12.0],
        }
    return {
        "passive_entry_score": [1.2, 1.35, 1.5],
        "aggressive_entry_score": [1.4, 1.6, 1.8],
        "imbalance_trigger": [0.12, 0.16],
        "microprice_skew_trigger_ticks": [0.08, 0.1],
        "avi_trigger": [0.05, 0.1],
        "max_spread_ticks": [1.0, 2.0],
    }


async def run(args: argparse.Namespace) -> int:
    record_dir = Path(args.record_dir)
    record_dir.mkdir(parents=True, exist_ok=True)

    rest_client = HyperliquidRestClient(testnet=False)
    symbol_info = load_perp_symbol_info(rest_client, args.coin)
    rest_client.close()
    cfg = _build_cfg(symbol_info)
    replay_cfg = _build_replay_cfg(symbol_info)

    latest_report: dict = {}
    satisfactory = False
    for slice_index in range(1, args.max_slices + 1):
        logger.info(
            "Collecting %s slice %d/%d for %.1fs into %s",
            symbol_info.coin,
            slice_index,
            args.max_slices,
            args.slice_seconds,
            record_dir,
        )
        await _collect_slice(
            symbol_info=symbol_info,
            cfg=cfg,
            duration=args.slice_seconds,
            record_dir=record_dir,
            print_every_ms=args.print_every_ms,
        )

        replay = ReplayEngine(cfg, replay_cfg).run(record_dir)
        summary = summarize_replay(replay)
        buckets = compute_score_bucket_analysis(replay, cfg)
        high_scores = _high_score_counts(buckets)
        tuned = sweep_strategy_configs(
            path=str(record_dir),
            base_cfg=cfg,
            candidate_values=_candidate_grid(symbol_info),
            min_entries=5 if ":" not in symbol_info.coin else 3,
            replay_cfg=replay_cfg,
        )[:10]

        satisfactory = (
            summary["trace_count"] >= args.target_traces
            and max(high_scores.values()) >= args.target_high_score_count
        )
        latest_report = {
            "symbol": symbol_info.coin,
            "slice_index": slice_index,
            "satisfactory": satisfactory,
            "criteria": {
                "target_traces": args.target_traces,
                "target_high_score_count": args.target_high_score_count,
            },
            "symbol_info": {
                "tick_size": symbol_info.tick_size,
                "step_size": symbol_info.step_size,
                "maker_fee_bps": symbol_info.maker_fee_bps,
                "taker_fee_bps": symbol_info.taker_fee_bps,
            },
            "replay": summary,
            "high_score_counts": high_scores,
            "top_tuned_configs": [
                {
                    "objective": item.objective,
                    "entry_count": item.entry_count,
                    "avg_net_500ms": item.avg_net_500ms,
                    "avg_net_1000ms": item.avg_net_1000ms,
                    "avg_raw_500ms": item.avg_raw_500ms,
                    "avg_raw_1000ms": item.avg_raw_1000ms,
                    "config": item.config,
                }
                for item in tuned
            ],
        }
        report_path = record_dir / "campaign_report.json"
        report_path.write_text(json.dumps(latest_report, indent=2, sort_keys=True), encoding="utf-8")
        logger.info(
            "%s after slice %d: traces=%d high_scores=%s entries=%d satisfactory=%s",
            symbol_info.coin,
            slice_index,
            summary["trace_count"],
            high_scores,
            summary["entry_count"],
            satisfactory,
        )
        if satisfactory:
            break

    print(json.dumps(latest_report, indent=2, sort_keys=True))
    return 0 if satisfactory else 2


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
