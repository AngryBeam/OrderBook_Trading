"""Shared health reporting and stop criteria for long-running shadow collectors."""

from __future__ import annotations

import asyncio
import json
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


ENTRY_ACTIONS = {"LONG_PASSIVE", "LONG_AGGRESSIVE", "SHORT_PASSIVE", "SHORT_AGGRESSIVE"}


@dataclass
class SymbolRuntimeStats:
    symbol: str
    book_events: int = 0
    trade_events: int = 0
    decisions: int = 0
    entries: int = 0
    stale_decisions: int = 0
    gateway_errors: int = 0
    last_decision_ts: int | None = None
    last_action: str | None = None
    last_regime: str | None = None
    action_counts: Counter[str] = field(default_factory=Counter)
    regime_counts: Counter[str] = field(default_factory=Counter)

    def record_book_event(self) -> None:
        self.book_events += 1

    def record_trade_event(self) -> None:
        self.trade_events += 1

    def record_gateway_error(self) -> None:
        self.gateway_errors += 1

    def record_evaluation(self, *, ts: int, action: str, regime: str, stale: bool) -> None:
        self.decisions += 1
        self.last_decision_ts = ts
        self.last_action = action
        self.last_regime = regime
        self.action_counts[action] += 1
        self.regime_counts[regime] += 1
        if action in ENTRY_ACTIONS:
            self.entries += 1
        if stale:
            self.stale_decisions += 1

    def as_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "book_events": self.book_events,
            "trade_events": self.trade_events,
            "decisions": self.decisions,
            "entries": self.entries,
            "stale_decisions": self.stale_decisions,
            "gateway_errors": self.gateway_errors,
            "last_decision_ts": self.last_decision_ts,
            "last_action": self.last_action,
            "last_regime": self.last_regime,
            "action_counts": dict(self.action_counts),
            "regime_counts": dict(self.regime_counts),
        }


class ShadowRunMonitor:
    def __init__(
        self,
        *,
        record_root: Path,
        symbol_stats: dict[str, SymbolRuntimeStats],
        health_interval_ms: int,
        target_entries_per_symbol: int,
        max_record_root_mb: float,
        health_file_name: str = "health.json",
    ):
        self.record_root = record_root
        self.symbol_stats = symbol_stats
        self.health_interval_ms = max(1_000, health_interval_ms)
        self.target_entries_per_symbol = max(0, target_entries_per_symbol)
        self.max_record_root_bytes = int(max(0.0, max_record_root_mb) * 1024 * 1024)
        self.health_path = self.record_root / health_file_name
        self.started_at_monotonic = time.monotonic()

    async def run(self, stop_event: asyncio.Event) -> None:
        self.write_health(status="running")
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self.health_interval_ms / 1_000.0)
            except asyncio.TimeoutError:
                pass
            payload = self.write_health(status="running")
            if self._should_stop(payload):
                stop_event.set()
                self.write_health(status="stop_requested")
                return
        self.write_health(status="stopping")

    def write_health(self, *, status: str) -> dict:
        root_bytes = self._record_root_bytes()
        payload = {
            "status": status,
            "record_root": str(self.record_root),
            "uptime_seconds": max(0.0, time.monotonic() - self.started_at_monotonic),
            "record_root_bytes": root_bytes,
            "target_entries_per_symbol": self.target_entries_per_symbol,
            "max_record_root_mb": self.max_record_root_bytes / (1024 * 1024) if self.max_record_root_bytes else 0.0,
            "symbols": {
                symbol: stats.as_dict()
                for symbol, stats in sorted(self.symbol_stats.items())
            },
        }
        self.health_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        return payload

    def _should_stop(self, payload: dict) -> bool:
        if self.target_entries_per_symbol > 0:
            symbol_payloads = payload["symbols"].values()
            if symbol_payloads and all(int(item["entries"]) >= self.target_entries_per_symbol for item in symbol_payloads):
                return True
        if self.max_record_root_bytes > 0 and int(payload["record_root_bytes"]) >= self.max_record_root_bytes:
            return True
        return False

    def _record_root_bytes(self) -> int:
        total = 0
        for path in self.record_root.rglob("*"):
            if path.is_file():
                total += path.stat().st_size
        return total
