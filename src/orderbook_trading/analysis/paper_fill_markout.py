"""Post-fill markout analysis for paper lifecycle recordings."""

from __future__ import annotations

import json
import statistics
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class FillMarkoutSummary:
    symbol: str
    entry_fill_count: int
    action_counts: dict[str, int]
    horizon_sample_counts: dict[int, int]
    avg_raw_ticks: dict[int, float]
    avg_net_ticks: dict[int, float]
    net_positive_rate: dict[int, float]
    median_fee_ticks: float
    mean_fee_ticks: float
    by_action: dict[str, dict]

    def as_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "entry_fill_count": self.entry_fill_count,
            "action_counts": self.action_counts,
            "horizon_sample_counts": self.horizon_sample_counts,
            "avg_raw_ticks": self.avg_raw_ticks,
            "avg_net_ticks": self.avg_net_ticks,
            "net_positive_rate": self.net_positive_rate,
            "median_fee_ticks": self.median_fee_ticks,
            "mean_fee_ticks": self.mean_fee_ticks,
            "by_action": self.by_action,
        }


def analyze_paper_fill_markouts(
    *,
    record_dir: str | Path,
    symbol: str,
    tick_size: float,
    markout_horizons_ms: tuple[int, ...],
) -> FillMarkoutSummary:
    record_path = Path(record_dir)
    features = _load_feature_mid_series(record_path / "features.ndjson")
    timestamps = [item[0] for item in features]
    mids = [item[1] for item in features]

    raw_by_horizon: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    net_by_horizon: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    raw_by_action: dict[str, dict[int, list[float]]] = {}
    net_by_action: dict[str, dict[int, list[float]]] = {}
    action_counts: Counter[str] = Counter()
    fee_ticks: list[float] = []
    fee_ticks_by_action: dict[str, list[float]] = {}

    fills_path = record_path / "fills.ndjson"
    if not fills_path.exists() or not timestamps:
        return _build_summary(
            symbol=symbol,
            action_counts=action_counts,
            raw_by_horizon=raw_by_horizon,
            net_by_horizon=net_by_horizon,
            fee_ticks=fee_ticks,
        )

    for fill in _iter_json_lines(fills_path):
        if not bool(fill.get("is_entry")):
            continue
        side = str(fill.get("side") or "").upper()
        if side not in {"BUY", "SELL"}:
            continue
        fill_ts = int(fill.get("timestamp") or 0)
        fill_price = float(fill.get("price") or 0.0)
        qty = float(fill.get("qty") or 0.0)
        if fill_ts <= 0 or fill_price <= 0 or qty <= 0:
            continue
        action = _entry_action(side=side, post_only=bool(fill.get("post_only")))
        action_counts[action] += 1
        fill_fee_ticks = float(fill.get("fee") or 0.0) / max(qty * tick_size, 1e-12)
        fee_ticks.append(fill_fee_ticks)
        fee_ticks_by_action.setdefault(action, []).append(fill_fee_ticks)
        action_raw = raw_by_action.setdefault(action, {horizon: [] for horizon in markout_horizons_ms})
        action_net = net_by_action.setdefault(action, {horizon: [] for horizon in markout_horizons_ms})

        for horizon_ms in markout_horizons_ms:
            idx = bisect_left(timestamps, fill_ts + horizon_ms)
            if idx >= len(timestamps):
                continue
            future_mid = mids[idx]
            raw_ticks = _raw_markout_ticks(side=side, fill_price=fill_price, future_mid=future_mid, tick_size=tick_size)
            raw_by_horizon[horizon_ms].append(raw_ticks)
            net_ticks = raw_ticks - fill_fee_ticks
            net_by_horizon[horizon_ms].append(net_ticks)
            action_raw[horizon_ms].append(raw_ticks)
            action_net[horizon_ms].append(net_ticks)

    return _build_summary(
        symbol=symbol,
        action_counts=action_counts,
        raw_by_horizon=raw_by_horizon,
        net_by_horizon=net_by_horizon,
        fee_ticks=fee_ticks,
        raw_by_action=raw_by_action,
        net_by_action=net_by_action,
        fee_ticks_by_action=fee_ticks_by_action,
    )


def _load_feature_mid_series(path: Path) -> list[tuple[int, float]]:
    rows: list[tuple[int, float]] = []
    if not path.exists():
        return rows
    for item in _iter_json_lines(path):
        ts = item.get("ts")
        mid = item.get("mid")
        if ts is None or mid is None:
            continue
        rows.append((int(ts), float(mid)))
    rows.sort(key=lambda item: item[0])
    return rows


def _iter_json_lines(path: Path) -> Iterable[dict]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _entry_action(*, side: str, post_only: bool) -> str:
    direction = "LONG" if side == "BUY" else "SHORT"
    mode = "PASSIVE" if post_only else "AGGRESSIVE"
    return f"{direction}_{mode}"


def _raw_markout_ticks(*, side: str, fill_price: float, future_mid: float, tick_size: float) -> float:
    if side == "BUY":
        return (future_mid - fill_price) / max(tick_size, 1e-12)
    return (fill_price - future_mid) / max(tick_size, 1e-12)


def _average(values: list[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def _positive_rate(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(1 for value in values if value > 0) / len(values)


def _build_summary(
    *,
    symbol: str,
    action_counts: Counter[str],
    raw_by_horizon: dict[int, list[float]],
    net_by_horizon: dict[int, list[float]],
    fee_ticks: list[float],
    raw_by_action: dict[str, dict[int, list[float]]] | None = None,
    net_by_action: dict[str, dict[int, list[float]]] | None = None,
    fee_ticks_by_action: dict[str, list[float]] | None = None,
) -> FillMarkoutSummary:
    raw_by_action = raw_by_action or {}
    net_by_action = net_by_action or {}
    fee_ticks_by_action = fee_ticks_by_action or {}
    by_action = {}
    for action in sorted(action_counts):
        action_raw = raw_by_action.get(action, {})
        action_net = net_by_action.get(action, {})
        action_fees = fee_ticks_by_action.get(action, [])
        by_action[action] = {
            "entry_fill_count": action_counts[action],
            "horizon_sample_counts": {horizon: len(action_net.get(horizon, [])) for horizon in net_by_horizon},
            "avg_raw_ticks": {horizon: _average(action_raw.get(horizon, [])) for horizon in raw_by_horizon},
            "avg_net_ticks": {horizon: _average(action_net.get(horizon, [])) for horizon in net_by_horizon},
            "net_positive_rate": {horizon: _positive_rate(action_net.get(horizon, [])) for horizon in net_by_horizon},
            "median_fee_ticks": statistics.median(action_fees) if action_fees else 0.0,
            "mean_fee_ticks": _average(action_fees),
        }
    return FillMarkoutSummary(
        symbol=symbol,
        entry_fill_count=sum(action_counts.values()),
        action_counts=dict(action_counts),
        horizon_sample_counts={horizon: len(values) for horizon, values in net_by_horizon.items()},
        avg_raw_ticks={horizon: _average(values) for horizon, values in raw_by_horizon.items()},
        avg_net_ticks={horizon: _average(values) for horizon, values in net_by_horizon.items()},
        net_positive_rate={horizon: _positive_rate(values) for horizon, values in net_by_horizon.items()},
        median_fee_ticks=statistics.median(fee_ticks) if fee_ticks else 0.0,
        mean_fee_ticks=_average(fee_ticks),
        by_action=by_action,
    )
