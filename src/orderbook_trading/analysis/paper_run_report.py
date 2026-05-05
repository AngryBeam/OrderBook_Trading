"""Paper run funnel and execution-quality reporting."""

from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

from orderbook_trading.analysis.entry_edge_analysis import manifest_symbol_name
from orderbook_trading.analysis.paper_fill_markout import analyze_paper_fill_markouts


def build_paper_run_report(
    *,
    run_dir: str | Path,
    markout_horizons_ms: tuple[int, ...] = (),
) -> dict:
    run_path = Path(run_dir)
    manifest = _load_json(run_path / "manifest.json") or {}
    health = _load_json(run_path / "health.json") or {}
    rows = []
    for symbol_info in manifest.get("symbols", []):
        symbol = manifest_symbol_name(symbol_info)
        record_dir = Path(str(symbol_info.get("record_dir") or ""))
        tick_size = float(symbol_info.get("tick_size") or 0.0)
        symbol_health = (health.get("symbols") or {}).get(symbol, {})
        row = {
            "symbol": symbol,
            "record_dir": str(record_dir),
            "tick_size": tick_size,
            "health": symbol_health,
            "funnel": _build_funnel(record_dir, symbol_health),
            "orders": _summarize_orders(record_dir / "orders.ndjson"),
            "trades": _summarize_trades(record_dir / "trades.ndjson"),
        }
        if markout_horizons_ms and tick_size > 0:
            markout = analyze_paper_fill_markouts(
                record_dir=record_dir,
                symbol=symbol,
                tick_size=tick_size,
                markout_horizons_ms=markout_horizons_ms,
            )
            row["markout"] = markout.as_dict()
        rows.append(row)
    return {
        "run_dir": str(run_path),
        "mode": manifest.get("mode"),
        "venue": manifest.get("venue"),
        "strategy_overrides": manifest.get("strategy_overrides") or {},
        "profile_overrides": manifest.get("profile_overrides") or {},
        "symbols": rows,
    }


def _build_funnel(record_dir: Path, health: dict) -> dict:
    decisions = int(health.get("decisions") or 0)
    entries = int(health.get("entries") or 0)
    entry_fills = int(health.get("entry_fills") or 0)
    completed_trades = int(health.get("completed_trades") or 0)
    canceled_orders = int(health.get("canceled_orders") or 0)
    submitted = _count_event(record_dir / "orders.ndjson", "entry_submitted")
    entry_canceled = _count_event(record_dir / "orders.ndjson", "entry_canceled")
    return {
        "decisions": decisions,
        "entries": entries,
        "entry_orders_submitted": submitted,
        "entry_fills": entry_fills,
        "completed_trades": completed_trades,
        "canceled_orders_health": canceled_orders,
        "entry_orders_canceled": entry_canceled,
        "entry_signal_rate": _ratio(entries, decisions),
        "entry_fill_rate_vs_entries": _ratio(entry_fills, entries),
        "entry_fill_rate_vs_submitted": _ratio(entry_fills, submitted),
        "entry_cancel_to_submitted_rate": _ratio(entry_canceled, submitted),
    }


def _summarize_orders(path: Path) -> dict:
    event_counts: Counter[str] = Counter()
    cancel_reason_counts: Counter[str] = Counter()
    entry_submitted_by_tag: Counter[str] = Counter()
    by_client_order_id: dict[str, list[dict]] = defaultdict(list)
    for event in _iter_json_lines(path):
        event_type = str(event.get("event_type") or "")
        event_counts[event_type] += 1
        if event_type == "entry_canceled":
            cancel_reason_counts[str(event.get("cancel_reason") or "unknown")] += 1
        client_order_id = event.get("client_order_id")
        if client_order_id:
            by_client_order_id[str(client_order_id)].append(event)
        if event_type == "entry_submitted":
            entry_submitted_by_tag[str(event.get("tag") or "")] += 1

    cancel_ages_ms: list[float] = []
    fill_ages_ms: list[float] = []
    terminal_states: Counter[str] = Counter()
    for events in by_client_order_id.values():
        submitted = next((event for event in events if event.get("event_type") == "entry_submitted"), None)
        if submitted is None:
            continue
        filled = next((event for event in events if event.get("event_type") == "fill" and bool(event.get("is_entry"))), None)
        canceled = next((event for event in events if event.get("event_type") == "entry_canceled"), None)
        if filled is not None:
            terminal_states["filled"] += 1
            age = _event_age_ms(submitted, filled)
            if age is not None:
                fill_ages_ms.append(age)
        elif canceled is not None:
            terminal_states["canceled"] += 1
            age = _event_age_ms(submitted, canceled)
            if age is not None:
                cancel_ages_ms.append(age)
        else:
            terminal_states["open_or_other"] += 1

    return {
        "event_counts": dict(event_counts),
        "entry_cancel_reason_counts": dict(cancel_reason_counts),
        "entry_submitted_by_tag": dict(entry_submitted_by_tag),
        "entry_terminal_states": dict(terminal_states),
        "cancel_age_ms": _distribution(cancel_ages_ms),
        "fill_age_ms": _distribution(fill_ages_ms),
    }


def _summarize_trades(path: Path) -> dict:
    trades = list(_iter_json_lines(path))
    net_values = [float(item.get("net_pnl") or 0.0) for item in trades]
    gross_values = [float(item.get("gross_pnl") or 0.0) for item in trades]
    fee_values = [float(item.get("fees") or 0.0) for item in trades]
    holding_values = [float(item.get("holding_ms") or 0.0) for item in trades]
    wins = sum(1 for value in net_values if value > 0)
    return {
        "completed_trades": len(trades),
        "wins": wins,
        "losses": len(trades) - wins,
        "win_rate": _ratio(wins, len(trades)),
        "gross_pnl": sum(gross_values),
        "fees": sum(fee_values),
        "net_pnl": sum(net_values),
        "avg_net_pnl": statistics.fmean(net_values) if net_values else 0.0,
        "holding_ms": _distribution(holding_values),
    }


def _event_age_ms(submitted: dict, terminal: dict) -> float | None:
    start = submitted.get("submit_ts") or submitted.get("ack_ts")
    end = terminal.get("done_ts") or terminal.get("ack_ts") or terminal.get("submit_ts")
    if start is None or end is None:
        return None
    return float(end) - float(start)


def _count_event(path: Path, event_type: str) -> int:
    return sum(1 for event in _iter_json_lines(path) if event.get("event_type") == event_type)


def _distribution(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "min": 0.0, "p50": 0.0, "p90": 0.0, "max": 0.0, "mean": 0.0}
    ordered = sorted(values)
    return {
        "count": len(values),
        "min": min(values),
        "p50": statistics.median(values),
        "p90": ordered[int(0.9 * (len(ordered) - 1))],
        "max": max(values),
        "mean": statistics.fmean(values),
    }


def _ratio(numerator: int | float, denominator: int | float) -> float:
    return float(numerator) / float(denominator) if denominator else 0.0


def _load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _iter_json_lines(path: Path) -> Iterable[dict]:
    if not path.exists():
        return
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue
