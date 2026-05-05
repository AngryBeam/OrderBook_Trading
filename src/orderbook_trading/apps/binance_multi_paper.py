"""Run live-data paper lifecycle validation for multiple Binance USD-M symbols."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from orderbook_trading.adapters.binance.gateway import BinanceUsdmGateway
from orderbook_trading.adapters.binance.rest import BinanceUsdmRestClient
from orderbook_trading.adapters.binance.rules import BinanceUsdmSymbolInfo, load_usdm_symbol_info
from orderbook_trading.apps.paper_monitoring import PaperRunMonitor, PaperSymbolRuntimeStats
from orderbook_trading.apps.paper_runtime import PaperTrader
from orderbook_trading.execution.execution_manager import ExecutionManager
from orderbook_trading.execution.paper import PaperExecutionClient
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.risk.risk_manager import RiskManager
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.config_overrides import apply_config_overrides, parse_overrides, parse_profile_overrides
from orderbook_trading.strategy.profiles import apply_strategy_profile
from orderbook_trading.strategy.strategy_engine import StrategyEngine


logger = logging.getLogger(__name__)


DEFAULT_PAPER_SYMBOLS: tuple[str, ...] = ("BTCUSDC", "ETHUSDC", "BNBUSDC")


@dataclass(frozen=True)
class SymbolRunResult:
    symbol: str
    record_dir: str
    book_events: int
    trade_events: int
    fills: int
    entry_fills: int
    exit_fills: int
    completed_trades: int
    forced_flatten_fills: int
    final_position_qty: float
    net_pnl: float


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run live-data paper trading for multiple Binance USD-M symbols")
    parser.add_argument("--symbols", nargs="+", default=list(DEFAULT_PAPER_SYMBOLS), help="Binance USD-M symbols to monitor")
    parser.add_argument("--record-root", required=True, help="Root directory where per-symbol recordings are written")
    parser.add_argument("--duration", type=float, default=0.0, help="How long to run before stopping; 0 means until stopped")
    parser.add_argument("--depth-speed", default="100ms", help="Depth stream speed: 100ms, 500ms, or empty for default")
    parser.add_argument("--maker-fee-bps", type=float, default=0.0, help="Maker fee or rebate in bps")
    parser.add_argument("--taker-fee-bps", type=float, default=4.0, help="Taker fee in bps")
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    parser.add_argument("--print-every-ms", type=int, default=30_000, help="Summary print cadence per symbol")
    parser.add_argument("--health-every-ms", type=int, default=10_000, help="How often to refresh run health.json")
    parser.add_argument("--target-fills-per-symbol", type=int, default=0, help="Stop once every symbol has at least this many fills")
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
    target_fills_per_symbol: int,
    max_record_root_mb: float,
    log_level: str,
    global_overrides: dict[str, object] | None = None,
    profile_overrides: dict[str, dict[str, object]] | None = None,
    symbol_infos: list[BinanceUsdmSymbolInfo],
) -> dict:
    return {
        "mode": "paper",
        "venue": "binance_usdm",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_root": str(record_root),
        "duration_seconds": duration,
        "depth_speed": depth_speed,
        "print_every_ms": print_every_ms,
        "health_every_ms": health_every_ms,
        "target_fills_per_symbol": target_fills_per_symbol,
        "max_record_root_mb": max_record_root_mb,
        "log_level": log_level,
        "strategy_overrides": global_overrides or {},
        "profile_overrides": profile_overrides or {},
        "paper_fill_model": "aggressive_at_touch; passive_on_market_through_or_eta_prob; forced_flatten_at_touch_on_stop",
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
    stats: PaperSymbolRuntimeStats,
) -> SymbolRunResult:
    cfg = build_strategy_config(
        symbol_info,
        maker_fee_bps=maker_fee_bps,
        taker_fee_bps=taker_fee_bps,
        global_overrides=global_overrides,
        profile_overrides=profile_overrides,
    )
    engine = StrategyEngine(cfg)
    risk = RiskManager(cfg)
    adapter = PaperExecutionClient()
    execution = ExecutionManager(adapter, symbol=symbol_info.symbol)
    record_dir = record_root / sanitize_symbol_for_path(symbol_info.symbol)
    recorder = Recorder(record_dir)
    trader = PaperTrader(
        symbol=symbol_info.symbol,
        cfg=cfg,
        engine=engine,
        risk=risk,
        execution=execution,
        adapter=adapter,
        recorder=recorder,
        stats=stats,
        print_every_ms=print_every_ms,
    )
    gateway = BinanceUsdmGateway(
        symbol=symbol_info.symbol,
        depth_speed=depth_speed,
        on_book_snapshot=trader.on_book_snapshot,
        on_trade=trader.on_trade,
        on_error=lambda exc: _handle_gateway_error(symbol_info.symbol, stats, exc),
    )

    logger.info(
        "Starting Binance paper collector for %s tick_size=%s maker_fee_bps=%s taker_fee_bps=%s -> %s",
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
        try:
            await gateway.stop()
        except Exception as exc:
            stats.record_gateway_error()
            logger.warning("%s paper gateway stop error: %s", symbol_info.symbol, exc)
        try:
            try:
                trader.force_flatten(reason="end_of_run")
            except Exception as exc:
                stats.record_gateway_error()
                logger.warning("%s paper forced-flatten error: %s", symbol_info.symbol, exc)
        finally:
            recorder.close()
        logger.info(
            "Stopped Binance paper collector for %s book_events=%d trade_events=%d fills=%d entry_fills=%d completed_trades=%d net_pnl=%.4f",
            symbol_info.symbol,
            stats.book_events,
            stats.trade_events,
            stats.fills,
            stats.entry_fills,
            stats.completed_trades,
            stats.net_pnl,
        )
    return SymbolRunResult(
        symbol=symbol_info.symbol,
        record_dir=str(record_dir),
        book_events=stats.book_events,
        trade_events=stats.trade_events,
        fills=stats.fills,
        entry_fills=stats.entry_fills,
        exit_fills=stats.exit_fills,
        completed_trades=stats.completed_trades,
        forced_flatten_fills=stats.forced_flatten_fills,
        final_position_qty=stats.position_qty,
        net_pnl=stats.net_pnl,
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
            target_fills_per_symbol=args.target_fills_per_symbol,
            max_record_root_mb=args.max_record_root_mb,
            log_level=args.log_level,
            global_overrides=global_overrides,
            profile_overrides=profile_overrides,
            symbol_infos=symbol_infos,
        ),
    )

    stop_event = asyncio.Event()
    stats_by_symbol = {info.symbol: PaperSymbolRuntimeStats(symbol=info.symbol) for info in symbol_infos}
    monitor = PaperRunMonitor(
        record_root=record_root,
        symbol_stats=stats_by_symbol,
        health_interval_ms=args.health_every_ms,
        target_fills_per_symbol=args.target_fills_per_symbol,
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
            name=f"binance-paper-{info.symbol}",
        )
        for info in symbol_infos
    ]
    monitor_task = asyncio.create_task(monitor.run(stop_event), name="binance-paper-monitor")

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

    _write_json(
        record_root / "summary.json",
        {
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "results": [asdict(item) for item in results],
            "health": monitor.write_health(status="stopped"),
        },
    )
    return 0


def _handle_gateway_error(symbol: str, stats: PaperSymbolRuntimeStats, exc: Exception) -> None:
    stats.record_gateway_error()
    logger.warning("%s paper gateway error: %s", symbol, exc)


def main() -> int:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
