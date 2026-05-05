"""NDJSON recorder for market events, features, decisions, and orders."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any


class Recorder:
    """Write replay-ready structured logs to a recording directory."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._handles = {
            "market": (self.root / "market.ndjson").open("a", encoding="utf-8"),
            "features": (self.root / "features.ndjson").open("a", encoding="utf-8"),
            "decisions": (self.root / "decisions.ndjson").open("a", encoding="utf-8"),
            "orders": (self.root / "orders.ndjson").open("a", encoding="utf-8"),
            "fills": (self.root / "fills.ndjson").open("a", encoding="utf-8"),
            "trades": (self.root / "trades.ndjson").open("a", encoding="utf-8"),
        }

    def close(self) -> None:
        for handle in self._handles.values():
            handle.close()

    def log_market_event(self, stream: str, event: Any) -> None:
        payload = {"stream": stream, "data": self._normalize(event)}
        self._write("market", payload)

    def log_feature_snapshot(self, feat: Any) -> None:
        self._write("features", self._normalize(feat))

    def log_decision(self, decision: Any) -> None:
        self._write("decisions", self._normalize(decision))

    def log_order_lifecycle(self, event: dict[str, Any]) -> None:
        self._write("orders", self._normalize(event))

    def log_fill(self, event: dict[str, Any]) -> None:
        self._write("fills", self._normalize(event))

    def log_trade_summary(self, event: dict[str, Any]) -> None:
        self._write("trades", self._normalize(event))

    def _write(self, stream: str, payload: Any) -> None:
        handle = self._handles[stream]
        handle.write(json.dumps(payload, sort_keys=True, separators=(",", ":")))
        handle.write("\n")
        handle.flush()

    def _normalize(self, payload: Any) -> Any:
        if is_dataclass(payload):
            return asdict(payload)
        if isinstance(payload, dict):
            return {str(key): self._normalize(value) for key, value in payload.items()}
        if isinstance(payload, (list, tuple)):
            return [self._normalize(value) for value in payload]
        return payload

    def __enter__(self) -> Recorder:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
