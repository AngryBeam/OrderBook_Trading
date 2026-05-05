"""Collect replay-ready shadow recordings for multiple Binance USD-M symbols."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from orderbook_trading.adapters.binance.gateway import BinanceUsdmGateway
from orderbook_trading.adapters.binance.rest import BinanceUsdmRestClient
from orderbook_trading.adapters.binance.rules import BinanceUsdmSymbolInfo, load_usdm_symbol_info
from orderbook_trading.apps.shadow_monitoring import ShadowRunMonitor, SymbolRuntimeStats
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.config_overrides import apply_config_overrides, parse_overrides, parse_profile_overrides
from orderbook_trading.strategy.profiles import apply_strategy_profile
from orderbook_trading.strategy.strategy_engine import StrategyEngine


logger = logging.getLogger(__name__)


DEFAULT_BACKGROUND_SYMBOLS: tuple[str, ...] = (
    "BTCUSDC",
    "ETHUSDC",
    "SOLUSDC",
    "BNBUSDC",
    "XRPUSDC",
    "LINKUSDC",
)


@dataclass(frozen=True)
class SymbolRunResult:
    symbol: str
    record_dir: str
    book_events: int
    trade_events: int


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Collect replay-ready shadow recordings for multiple Binance USD-M symbols")
    parser.add_argument("--symbols", nargs="+", default=list(DEFAULT_BACKGROUND_SYMBOLS), help="Binance USD-M symbols to monitor")
    parser.add_argument("--record-root", required=True, help="Root directory where per-symbol recordings are written")
    parser.add_argument("--duration", type=float, default=0.0, help="How long to run before stopping; 0 means until stopped")
    parser.add_argument("--depth-speed", default="100ms", help="Depth stream speed: 100ms, 500ms, or empty for default")
    parser.add_argument("--maker-fee-bps", type=float, default=0.0, help="Maker fee or rebate in bps used in live shadow decisions")
    parser.add_argument("--taker-fee-bps", type=float, default=0.0, help="Taker fee in bps used in live shadow decisions")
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


def sanitize_symbol_for_path(symbol: str) -> str:
    return symbol.replace("/", "_").replace(" ", "_").upper()


def build_strategy_config(
    symbol_info: BinanceUsdmSymbolInfo,
    *,
    maker_fee_bps: float,
    taker_fee_bps: float,
    global_overrides: dict[str, object] | None = None,
    profile_overrides: dict[str, dict[str, object]] | None = None,
) -> StrategyConfig:
    return apply_config_overrides(
        apply_strategy_profile(
        StrategyConfig(
            symbol=symbol_info.symbol,
            tick_size=symbol_info.tick_size,
            base_order_qty=symbol_info.step_size,
            maker_fee_bps=maker_fee_bps,
            taker_fee_bps=taker_fee_bps,
        ),
        venue="binance_usdm",
        ),
        global_overrides=global_overrides or {},
        profile_overrides=profile_overrides or {},
    )


def build_run_manifest(
    *,
    record_root: Path,
    duration: float,
    depth_speed: str,
    maker_fee_bps: float,
    taker_fee_bps: float,
    print_every_ms: int,
    health_every_ms: int,
    target_entries_per_symbol: int,
    max_record_root_mb: float,
    log_level: str,
    global_overrides: dict[str, object] | None = None,
    profile_overrides: dict[str, dict[str, object]] | None = None,
    symbol_infos: list[BinanceUsdmSymbolInfo],
) -> dict:
    return {
        "venue": "binance_usdm",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_root": str(record_root),
        "duration_seconds": duration,
        "depth_speed": depth_speed,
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
                "maker_fee_bps": maker_fee_bps,
                "taker_fee_bps": taker_fee_bps,
                "record_dir": str(record_root / sanitize_symbol_for_path(info.symbol)),
            }
            for info in symbol_infos
        ],
    }


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


async def collect_symbol(
    *,
    symbol_info: BinanceUsdmSymbolInfo,
    record_root: Path,
    depth_speed: str,
    maker_fee_bps: float,
    taker_fee_bps: float,
    global_overrides: dict[str, object],
    profile_overrides: dict[str, dict[str, object]],
    print_every_ms: int,
    stop_event: asyncio.Event,
    stats: SymbolRuntimeStats,
) -> SymbolRunResult:
    cfg = build_strategy_config(
        symbol_info,
        maker_fee_bps=maker_fee_bps,
        taker_fee_bps=taker_fee_bps,
        global_overrides=global_overrides,
        profile_overrides=profile_overrides,
    )
    engine = StrategyEngine(cfg)
    record_dir = record_root / sanitize_symbol_for_path(symbol_info.symbol)
    recorder = Recorder(record_dir)
    gateway = BinanceUsdmGateway(
        symbol=symbol_info.symbol,
        depth_speed=depth_speed,
        on_error=lambda exc: _handle_gateway_error(symbol_info.symbol, stats, exc),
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
            symbol_info.symbol,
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
        "Starting Binance shadow collector for %s tick_size=%s maker_fee_bps=%s taker_fee_bps=%s -> %s",
        symbol_info.symbol,
        symbol_info.tick_size,
        maker_fee_bps,
        taker_fee_bps,
        record_dir,
    )
    try:
        await gateway.start(include_trades=True)
        await stop_event.wait()
    finally:
        await gateway.stop()
        recorder.close()
        logger.info(
            "Stopped Binance shadow collector for %s book_events=%d trade_events=%d",
            symbol_info.symbol,
            book_events,
            trade_events,
        )
    return SymbolRunResult(
        symbol=symbol_info.symbol,
        record_dir=str(record_dir),
        book_events=book_events,
        trade_events=trade_events,
    )


async def run(args: argparse.Namespace) -> int:
    record_root = Path(args.record_root).resolve()
    record_root.mkdir(parents=True, exist_ok=True)
    global_overrides = parse_overrides(args.override)
    profile_overrides = parse_profile_overrides(args.profile_override)

    rest_client = BinanceUsdmRestClient()
    try:
        symbol_infos = [load_usdm_symbol_info(rest_client, symbol) for symbol in args.symbols]
    finally:
        rest_client.close()

    _write_json(
        record_root / "manifest.json",
        build_run_manifest(
            record_root=record_root,
            duration=args.duration,
            depth_speed=args.depth_speed,
            maker_fee_bps=args.maker_fee_bps,
            taker_fee_bps=args.taker_fee_bps,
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
    stats_by_symbol = {info.symbol: SymbolRuntimeStats(symbol=info.symbol) for info in symbol_infos}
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
                depth_speed=args.depth_speed,
                maker_fee_bps=args.maker_fee_bps,
                taker_fee_bps=args.taker_fee_bps,
                global_overrides=global_overrides,
                profile_overrides=profile_overrides,
                print_every_ms=args.print_every_ms,
                stop_event=stop_event,
                stats=stats_by_symbol[info.symbol],
            ),
            name=f"binance-shadow-{info.symbol}",
        )
        for info in symbol_infos
    ]
    monitor_task = asyncio.create_task(monitor.run(stop_event), name="binance-shadow-monitor")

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
