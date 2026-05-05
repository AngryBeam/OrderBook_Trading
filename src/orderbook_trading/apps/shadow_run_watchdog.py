"""Background watchdog for long-running shadow collection runs."""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from orderbook_trading.strategy.config_overrides import format_override_args


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunCheckResult:
    run_dir: Path
    status: str
    alerts: list[str]
    payload: dict


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Watch shadow run directories for stale or stalled collectors")
    parser.add_argument("run_dirs", nargs="+", help="Run directories containing manifest.json and optional health.json")
    parser.add_argument("--poll-seconds", type=int, default=60, help="Polling interval in seconds")
    parser.add_argument("--health-stale-seconds", type=int, default=180, help="Alert when health.json is older than this")
    parser.add_argument(
        "--data-stale-seconds",
        type=int,
        default=300,
        help="Alert when a symbol's NDJSON files have not advanced for this many seconds",
    )
    parser.add_argument(
        "--auto-restart",
        action="store_true",
        help="Automatically stop alerted runs and start replacement runs from the original manifest settings",
    )
    parser.add_argument(
        "--restart-cooldown-seconds",
        type=int,
        default=120,
        help="Minimum seconds between automatic restarts of the same logical run group",
    )
    parser.add_argument("--once", action="store_true", help="Run a single check and exit")
    parser.add_argument("--log-level", default="INFO", help="Python log level")
    return parser


def _utc_iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _pid_running(pid_file: Path) -> tuple[int | None, bool]:
    if not pid_file.exists():
        return None, False
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
    except Exception:
        return None, False
    if pid <= 0:
        return pid, False
    try:
        os.kill(pid, 0)
    except OSError:
        return pid, False
    return pid, True


def _load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _manifest_symbol_entries(manifest: dict) -> list[tuple[str, Path]]:
    entries: list[tuple[str, Path]] = []
    for symbol_info in manifest.get("symbols", []):
        symbol = str(symbol_info.get("coin", symbol_info.get("symbol", "unknown")))
        record_dir = symbol_info.get("record_dir")
        if not record_dir:
            continue
        entries.append((symbol, Path(record_dir)))
    return entries


def _should_restart(alerts: list[str]) -> bool:
    if any(alert == "process_not_running" for alert in alerts):
        return True
    if any(alert == "missing_health_json" for alert in alerts):
        return True
    if any(alert.startswith("symbol_stale:") for alert in alerts):
        return True
    return False


def _completed_normally(*, summary_path: Path, pid_running: bool) -> bool:
    return (not pid_running) and summary_path.exists()


def _next_run_dir(output_root: Path) -> Path:
    while True:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        candidate = output_root / timestamp
        if not candidate.exists():
            return candidate
        time.sleep(1)


def _stop_run_process(run_dir: Path, pid: int | None) -> None:
    if pid is None or pid <= 0:
        return
    try:
        os.kill(pid, signal.SIGTERM)
        logger.warning("Sent SIGTERM to PID %s for %s", pid, run_dir)
    except OSError:
        return


def _start_replacement_run(run_dir: Path, manifest: dict) -> Path:
    if not manifest:
        raise ValueError(f"Missing manifest for {run_dir}")
    symbols = manifest.get("symbols", [])
    if not symbols:
        raise ValueError(f"Manifest for {run_dir} does not contain symbols")

    venue = str(manifest.get("venue") or "hyperliquid")
    global_overrides = manifest.get("strategy_overrides") or {}
    profile_overrides = manifest.get("profile_overrides") or {}
    duration = float(manifest.get("duration_seconds", 0.0) or 0.0)
    print_every_ms = int(manifest.get("print_every_ms", 30_000) or 30_000)
    health_every_ms = int(manifest.get("health_every_ms", 10_000) or 10_000)
    target_entries_per_symbol = int(manifest.get("target_entries_per_symbol", 0) or 0)
    max_record_root_mb = float(manifest.get("max_record_root_mb", 0.0) or 0.0)
    log_level = str(manifest.get("log_level") or "INFO")
    output_root = run_dir.parent
    new_run_dir = _next_run_dir(output_root)
    new_run_dir.mkdir(parents=True, exist_ok=True)
    log_file = new_run_dir / "shadow.log"
    pid_file = new_run_dir / "shadow.pid"

    command = [sys.executable]
    if venue == "binance_usdm":
        maker_fee_bps = float(symbols[0].get("maker_fee_bps", 0.0) or 0.0)
        taker_fee_bps = float(symbols[0].get("taker_fee_bps", 0.0) or 0.0)
        depth_speed = str(manifest.get("depth_speed") or "100ms")
        monitored = [str(item["symbol"]) for item in symbols]
        command += [
            "-m",
            "orderbook_trading.apps.binance_multi_shadow",
            "--record-root",
            str(new_run_dir),
            "--duration",
            str(duration),
            "--depth-speed",
            depth_speed,
            "--maker-fee-bps",
            str(maker_fee_bps),
            "--taker-fee-bps",
            str(taker_fee_bps),
            "--print-every-ms",
            str(print_every_ms),
            "--health-every-ms",
            str(health_every_ms),
            "--target-entries-per-symbol",
            str(target_entries_per_symbol),
            "--max-record-root-mb",
            str(max_record_root_mb),
            "--log-level",
            log_level,
            "--symbols",
            *monitored,
        ]
        command += format_override_args(global_overrides=global_overrides, profile_overrides=profile_overrides)
    else:
        maker_fee_bps = float(symbols[0].get("maker_fee_bps", 0.0) or 0.0)
        taker_fee_bps = float(symbols[0].get("taker_fee_bps", 0.0) or 0.0)
        monitored = [str(item["coin"]) for item in symbols]
        command += [
            "-m",
            "orderbook_trading.apps.hyperliquid_multi_shadow",
            "--record-root",
            str(new_run_dir),
            "--duration",
            str(duration),
            "--maker-fee-bps",
            str(maker_fee_bps),
            "--taker-fee-bps",
            str(taker_fee_bps),
            "--print-every-ms",
            str(print_every_ms),
            "--health-every-ms",
            str(health_every_ms),
            "--target-entries-per-symbol",
            str(target_entries_per_symbol),
            "--max-record-root-mb",
            str(max_record_root_mb),
            "--log-level",
            log_level,
            "--coins",
            *monitored,
        ]
        command += format_override_args(global_overrides=global_overrides, profile_overrides=profile_overrides)
        if bool(manifest.get("testnet")):
            command.append("--testnet")

    with log_file.open("wb") as handle:
        proc = subprocess.Popen(
            command,
            cwd=str(Path(__file__).resolve().parents[3]),
            stdout=handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    pid_file.write_text(f"{proc.pid}\n", encoding="utf-8")
    logger.warning("Started replacement run %s for %s", new_run_dir, run_dir)
    return new_run_dir


def check_run(
    run_dir: Path,
    *,
    health_stale_seconds: int,
    data_stale_seconds: int,
) -> RunCheckResult:
    now = time.time()
    alerts: list[str] = []

    pid_file = run_dir / "shadow.pid"
    health_path = run_dir / "health.json"
    manifest_path = run_dir / "manifest.json"
    summary_path = run_dir / "summary.json"
    log_path = run_dir / "shadow.log"
    watchdog_path = run_dir / "watchdog.json"

    pid, pid_running = _pid_running(pid_file)
    manifest = _load_json(manifest_path) or {}
    health = _load_json(health_path) or {}
    completed_normally = _completed_normally(summary_path=summary_path, pid_running=pid_running)

    if not pid_running and not completed_normally:
        alerts.append("process_not_running")

    health_mtime = health_path.stat().st_mtime if health_path.exists() else None
    health_age_seconds = None if health_mtime is None else max(0.0, now - health_mtime)
    if health_age_seconds is None and not completed_normally:
        alerts.append("missing_health_json")
    elif health_age_seconds is not None and health_age_seconds > health_stale_seconds and not completed_normally:
        alerts.append(f"health_stale>{health_stale_seconds}s")

    symbol_payloads: dict[str, dict] = {}
    for symbol, record_dir in _manifest_symbol_entries(manifest):
        ndjson_files = [
            record_dir / "market.ndjson",
            record_dir / "features.ndjson",
            record_dir / "decisions.ndjson",
        ]
        latest_data_mtime = None
        latest_file = None
        for path in ndjson_files:
            if not path.exists():
                continue
            mtime = path.stat().st_mtime
            if latest_data_mtime is None or mtime > latest_data_mtime:
                latest_data_mtime = mtime
                latest_file = str(path)
        idle_seconds = None if latest_data_mtime is None else max(0.0, now - latest_data_mtime)
        stale = latest_data_mtime is None or idle_seconds > data_stale_seconds
        if completed_normally:
            stale = False
        if stale:
            alerts.append(f"symbol_stale:{symbol}")
        symbol_payloads[symbol] = {
            "record_dir": str(record_dir),
            "latest_file": latest_file,
            "latest_data_at_utc": _utc_iso(latest_data_mtime),
            "idle_seconds": idle_seconds,
            "stale": stale,
            "health_symbol": (health.get("symbols") or {}).get(symbol),
        }

    status = "complete" if completed_normally else ("alert" if alerts else "ok")
    payload = {
        "checked_at_utc": _utc_iso(now),
        "status": status,
        "alerts": alerts,
        "completed_normally": completed_normally,
        "run_dir": str(run_dir),
        "pid": pid,
        "pid_running": pid_running,
        "health_path": str(health_path),
        "health_age_seconds": health_age_seconds,
        "health_updated_at_utc": _utc_iso(health_mtime),
        "log_path": str(log_path),
        "manifest_path": str(manifest_path),
        "summary_path": str(summary_path),
        "symbols": symbol_payloads,
    }
    watchdog_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return RunCheckResult(run_dir=run_dir, status=status, alerts=alerts, payload=payload)


def main() -> int:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    run_dirs = [Path(item).resolve() for item in args.run_dirs]
    restart_state: dict[str, float] = {}
    stop = False

    def handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, handle_signal)

    while True:
        any_alerts = False
        next_run_dirs: list[Path] = []
        for run_dir in run_dirs:
            result = check_run(
                run_dir,
                health_stale_seconds=args.health_stale_seconds,
                data_stale_seconds=args.data_stale_seconds,
            )
            if result.status == "complete":
                logger.info("Watchdog complete for %s", run_dir)
                continue
            if result.alerts:
                any_alerts = True
                logger.warning("Watchdog alerts for %s: %s", run_dir, ", ".join(result.alerts))
                if args.auto_restart and _should_restart(result.alerts):
                    logical_key = str(run_dir.parent / ",".join(sorted(result.payload["symbols"].keys())))
                    now = time.time()
                    last_restart = restart_state.get(logical_key, 0.0)
                    if now - last_restart >= max(1, args.restart_cooldown_seconds):
                        manifest = _load_json(run_dir / "manifest.json") or {}
                        _stop_run_process(run_dir, result.payload.get("pid"))
                        replacement = _start_replacement_run(run_dir, manifest)
                        restart_state[logical_key] = now
                        next_run_dirs.append(replacement)
                        continue
            else:
                logger.info("Watchdog OK for %s", run_dir)
            next_run_dirs.append(run_dir)
        run_dirs = next_run_dirs
        if not run_dirs:
            logger.info("No active runs left to watch, exiting")
            return 1 if any_alerts else 0
        if args.once or stop:
            return 1 if any_alerts else 0
        time.sleep(max(5, args.poll_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
