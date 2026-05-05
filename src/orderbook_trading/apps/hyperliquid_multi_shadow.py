"""Collect replay-ready shadow recordings for multiple Hyperliquid symbols."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
import time
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from orderbook_trading.adapters.hyperliquid.gateway import HyperliquidGateway
from orderbook_trading.adapters.hyperliquid.rest import HyperliquidRestClient
from orderbook_trading.adapters.hyperliquid.rules import HyperliquidSymbolInfo, load_perp_symbol_info
from orderbook_trading.apps.shadow_monitoring import ShadowRunMonitor, SymbolRuntimeStats
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.config_overrides import apply_config_overrides, parse_overrides, parse_profile_overrides
from orderbook_trading.strategy.profiles import apply_strategy_profile
from orderbook_trading.strategy.strategy_engine import StrategyEngine


logger = logging.getLogger(__name__)


DEFAULT_BACKGROUND_COINS: tuple[str, ...] = (
    "xyz:CL",
    "HYPE",
    "ETH",
    "xyz:BRENTOIL",
    "SOL",
    "xyz:SP500",
)


@dataclass(frozen=True)
class SymbolRunResult:
    coin: str
    record_dir: str
    book_events: int
    trade_events: int


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Collect replay-ready shadow recordings for multiple symbols")
    parser.add_argument("--coins", nargs="+", default=list(DEFAULT_BACKGROUND_COINS), help="Perp coins to monitor")
    parser.add_argument("--record-root", required=True, help="Root directory where per-symbol recordings are written")
    parser.add_argument("--duration", type=float, default=0.0, help="How long to run before stopping; 0 means until stopped")
    parser.add_argument("--testnet", action="store_true", help="Use Hyperliquid testnet")
    parser.add_argument("--maker-fee-bps", type=float, help="Override maker fee bps for all symbols in this run")
    parser.add_argument("--taker-fee-bps", type=float, help="Override taker fee bps for all symbols in this run")
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    parser.add_argument("--print-every-ms", type=int, default=30_000, help="Summary print cadence per symbol")
    parser.add_argument("--health-every-ms", type=int, default=10_000, help="How often to refresh run health.json")
    parser.add_argument("--target-entries-per-symbol", type=int, default=0, help="Stop once every symbol has at least this many entry signals")
    parser.add_argument("--max-record-root-mb", type=float, default=0.0, help="Stop once the run directory exceeds this many MB")
    parser.add_argument("--override", action="append", default=[], help="StrategyConfig override, format field=value")
    parser.add_argument(
        "--profile-override",
        action="append",
        default=[],
        help="Profile-specific StrategyConfig override, format profile.field=value",
    )
    return parser


def sanitize_coin_for_path(coin: str) -> str:
    return coin.replace(":", "__").replace("/", "_").replace(" ", "_")


def build_strategy_config(
    symbol_info: HyperliquidSymbolInfo,
    *,
    global_overrides: dict[str, object] | None = None,
    profile_overrides: dict[str, dict[str, object]] | None = None,
) -> StrategyConfig:
    return apply_config_overrides(
        apply_strategy_profile(
        StrategyConfig(
            symbol=symbol_info.coin,
            tick_size=symbol_info.tick_size,
            base_order_qty=symbol_info.step_size,
            maker_fee_bps=symbol_info.maker_fee_bps,
            taker_fee_bps=symbol_info.taker_fee_bps,
        ),
        venue="hyperliquid",
        ),
        global_overrides=global_overrides or {},
        profile_overrides=profile_overrides or {},
    )


def apply_fee_overrides(
    symbol_infos: list[HyperliquidSymbolInfo],
    *,
    maker_fee_bps: float | None,
    taker_fee_bps: float | None,
) -> list[HyperliquidSymbolInfo]:
    if maker_fee_bps is None and taker_fee_bps is None:
        return symbol_infos
    overridden: list[HyperliquidSymbolInfo] = []
    for info in symbol_infos:
        overridden.append(
            replace(
                info,
                maker_fee_bps=info.maker_fee_bps if maker_fee_bps is None else maker_fee_bps,
                taker_fee_bps=info.taker_fee_bps if taker_fee_bps is None else taker_fee_bps,
            )
        )
    return overridden


def build_run_manifest(
    *,
    record_root: Path,
    testnet: bool,
    duration: float,
    print_every_ms: int,
    health_every_ms: int,
    target_entries_per_symbol: int,
    max_record_root_mb: float,
    log_level: str,
    global_overrides: dict[str, object] | None = None,
    profile_overrides: dict[str, dict[str, object]] | None = None,
    symbol_infos: list[HyperliquidSymbolInfo],
) -> dict:
    return {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_root": str(record_root),
        "testnet": testnet,
        "duration_seconds": duration,
        "print_every_ms": print_every_ms,
        "health_every_ms": health_every_ms,
        "target_entries_per_symbol": target_entries_per_symbol,
        "max_record_root_mb": max_record_root_mb,
        "log_level": log_level,
        "strategy_overrides": global_overrides or {},
        "profile_overrides": profile_overrides or {},
        "symbols": [
            {
                **asdict(info),
                "step_size": info.step_size,
                "record_dir": str(record_root / sanitize_coin_for_path(info.coin)),
            }
            for info in symbol_infos
        ],
    }


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


async def collect_symbol(
    *,
    symbol_info: HyperliquidSymbolInfo,
    record_root: Path,
    testnet: bool,
    global_overrides: dict[str, object],
    profile_overrides: dict[str, dict[str, object]],
    print_every_ms: int,
    stop_event: asyncio.Event,
    stats: SymbolRuntimeStats,
) -> SymbolRunResult:
    cfg = build_strategy_config(symbol_info, global_overrides=global_overrides, profile_overrides=profile_overrides)
    engine = StrategyEngine(cfg)
    record_dir = record_root / sanitize_coin_for_path(symbol_info.coin)
    recorder = Recorder(record_dir)
    gateway = HyperliquidGateway(
        symbol=symbol_info.coin,
        testnet=testnet,
        on_error=lambda exc: _handle_gateway_error(symbol_info.coin, stats, exc),
    )
    last_print_ts = 0
    book_events = 0
    trade_events = 0

    def record_evaluation() -> None:
        evaluation = engine.last_evaluation
        if evaluation is None:
            return
        stats.record_evaluation(
            ts=evaluation.feature_snapshot.ts,
            action=evaluation.decision.action,
            regime=evaluation.decision.regime,
            stale=evaluation.feature_snapshot.stale,
        )
        recorder.log_feature_snapshot(evaluation.feature_snapshot)
        recorder.log_decision(evaluation.decision)

    def maybe_log_state() -> None:
        nonlocal last_print_ts
        evaluation = engine.last_evaluation
        if evaluation is None:
            return
        now_ms = int(time.time() * 1_000)
        if now_ms - last_print_ts < print_every_ms:
            return
        last_print_ts = now_ms
        feat = evaluation.feature_snapshot
        decision = evaluation.decision
        logger.info(
            "%s decision=%s regime=%s L=%.3f S=%.3f spread_ticks=%s fill_prob_bid=%.2f etd_bid=%.1f etd_ask=%.1f",
            symbol_info.coin,
            decision.action,
            decision.regime,
            decision.score_long,
            decision.score_short,
            f"{feat.spread_ticks:.2f}" if feat.spread_ticks is not None else "n/a",
            feat.fill_prob_bid1_2s or 0.0,
            feat.etd_bid_1_3_ms or float("inf"),
            feat.etd_ask_1_3_ms or float("inf"),
        )

    def handle_book_snapshot(snapshot: object) -> None:
        nonlocal book_events
        book_events += 1
        stats.record_book_event()
        recorder.log_market_event("book_snapshot", snapshot)
        engine.on_book_snapshot(snapshot)
        record_evaluation()
        maybe_log_state()

    def handle_trade(trade: object) -> None:
        nonlocal trade_events
        trade_events += 1
        stats.record_trade_event()
        recorder.log_market_event("trade", trade)
        engine.on_trade(trade)
        record_evaluation()
        maybe_log_state()

    gateway.on_book_snapshot = handle_book_snapshot
    gateway.on_trade = handle_trade

    logger.info(
        "Starting shadow collector for %s tick_size=%s maker_fee_bps=%s taker_fee_bps=%s -> %s",
        symbol_info.coin,
        symbol_info.tick_size,
        symbol_info.maker_fee_bps,
        symbol_info.taker_fee_bps,
        record_dir,
    )
    try:
        await gateway.start(include_trades=True)
        await stop_event.wait()
    finally:
        await gateway.stop()
        recorder.close()
        logger.info(
            "Stopped shadow collector for %s book_events=%d trade_events=%d",
            symbol_info.coin,
            book_events,
            trade_events,
        )
    return SymbolRunResult(
        coin=symbol_info.coin,
        record_dir=str(record_dir),
        book_events=book_events,
        trade_events=trade_events,
    )


async def run(args: argparse.Namespace) -> int:
    record_root = Path(args.record_root).resolve()
    record_root.mkdir(parents=True, exist_ok=True)
    global_overrides = parse_overrides(args.override)
    profile_overrides = parse_profile_overrides(args.profile_override)

    rest_client = HyperliquidRestClient(testnet=args.testnet)
    try:
        symbol_infos = [load_perp_symbol_info(rest_client, coin) for coin in args.coins]
    finally:
        rest_client.close()
    symbol_infos = apply_fee_overrides(
        symbol_infos,
        maker_fee_bps=args.maker_fee_bps,
        taker_fee_bps=args.taker_fee_bps,
    )

    manifest_path = record_root / "manifest.json"
    _write_json(
        manifest_path,
        build_run_manifest(
            record_root=record_root,
            testnet=args.testnet,
            duration=args.duration,
            print_every_ms=args.print_every_ms,
            health_every_ms=args.health_every_ms,
            target_entries_per_symbol=args.target_entries_per_symbol,
            max_record_root_mb=args.max_record_root_mb,
            log_level=args.log_level,
            global_overrides=global_overrides,
            profile_overrides=profile_overrides,
            symbol_infos=symbol_infos,
        ),
    )

    stop_event = asyncio.Event()
    stats_by_symbol = {info.coin: SymbolRuntimeStats(symbol=info.coin) for info in symbol_infos}
    monitor = ShadowRunMonitor(
        record_root=record_root,
        symbol_stats=stats_by_symbol,
        health_interval_ms=args.health_every_ms,
        target_entries_per_symbol=args.target_entries_per_symbol,
        max_record_root_mb=args.max_record_root_mb,
    )
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signum, stop_event.set)
        except NotImplementedError:
            pass

    tasks = [
        asyncio.create_task(
            collect_symbol(
                symbol_info=info,
                record_root=record_root,
                testnet=args.testnet,
                global_overrides=global_overrides,
                profile_overrides=profile_overrides,
                print_every_ms=args.print_every_ms,
                stop_event=stop_event,
                stats=stats_by_symbol[info.coin],
            ),
            name=f"shadow-{info.coin}",
        )
        for info in symbol_infos
    ]
    monitor_task = asyncio.create_task(monitor.run(stop_event), name="hyperliquid-shadow-monitor")

    try:
        if args.duration > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=args.duration)
            except asyncio.TimeoutError:
                stop_event.set()
        else:
            await stop_event.wait()
        results = await asyncio.gather(*tasks)
    except Exception:
        stop_event.set()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        monitor_task.cancel()
        await asyncio.gather(monitor_task, return_exceptions=True)
        raise
    finally:
        stop_event.set()
        await asyncio.gather(monitor_task, return_exceptions=True)

    summary = {
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "results": [asdict(item) for item in results],
    }
    _write_json(record_root / "summary.json", summary)
    monitor.write_health(status="stopped")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def _handle_gateway_error(symbol: str, stats: SymbolRuntimeStats, exc: Exception) -> None:
    stats.record_gateway_error()
    logger.warning("%s gateway error: %s", symbol, exc)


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
