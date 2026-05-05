"""Fast entry-level edge analysis over recorded feature and decision streams."""

from __future__ import annotations

import json
import math
import statistics
from bisect import bisect_left
from collections import Counter, deque
from dataclasses import dataclass, fields
from pathlib import Path

from orderbook_trading.core.types import BookSnapshot, TradePrint
from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.regime_classifier import RegimeClassifier
from orderbook_trading.strategy.signal_engine import SignalEngine
from orderbook_trading.strategy.strategy_engine import StrategyEngine


ENTRY_ACTIONS = {"LONG_PASSIVE", "LONG_AGGRESSIVE", "SHORT_PASSIVE", "SHORT_AGGRESSIVE"}
DEFAULT_MARKOUT_HORIZONS_MS: tuple[int, ...] = (100, 500, 1_000, 2_000)


@dataclass(frozen=True)
class FeeSchedule:
    maker_fee_bps: float
    taker_fee_bps: float


@dataclass(frozen=True)
class EntryEdgeSummary:
    symbol: str
    entry_count: int
    action_counts: dict[str, int]
    horizon_sample_counts: dict[int, int]
    avg_raw_ticks: dict[int, float]
    avg_net_ticks: dict[int, float]
    avg_expected_net_ticks: dict[int, float]
    net_positive_rate: dict[int, float]
    median_spread_ticks: float
    mean_spread_ticks: float
    median_mid: float
    mean_mid: float

    def as_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "entry_count": self.entry_count,
            "action_counts": self.action_counts,
            "horizon_sample_counts": self.horizon_sample_counts,
            "avg_raw_ticks": self.avg_raw_ticks,
            "avg_net_ticks": self.avg_net_ticks,
            "avg_expected_net_ticks": self.avg_expected_net_ticks,
            "net_positive_rate": self.net_positive_rate,
            "median_spread_ticks": self.median_spread_ticks,
            "mean_spread_ticks": self.mean_spread_ticks,
            "median_mid": self.median_mid,
            "mean_mid": self.mean_mid,
        }


@dataclass(frozen=True)
class PolicyFeatureSummary:
    symbol: str
    evaluations: int
    action_counts: dict[str, int]
    regime_counts: dict[str, int]
    max_score_long: float
    max_score_short: float
    entry_summary: EntryEdgeSummary

    def as_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "evaluations": self.evaluations,
            "action_counts": self.action_counts,
            "regime_counts": self.regime_counts,
            "max_score_long": self.max_score_long,
            "max_score_short": self.max_score_short,
            "entry_summary": self.entry_summary.as_dict(),
        }


def load_ndjson(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def iter_ndjson(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def manifest_symbol_name(symbol_info: dict) -> str:
    symbol = symbol_info.get("coin", symbol_info.get("symbol"))
    if symbol is None:
        raise KeyError("Manifest symbol entry is missing both 'coin' and 'symbol'")
    return str(symbol)


def analyze_entry_edges(
    *,
    record_dir: str | Path,
    symbol: str,
    tick_size: float,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> EntryEdgeSummary:
    return analyze_entry_edges_many(
        record_dirs=[record_dir],
        symbol=symbol,
        tick_size=tick_size,
        fee_schedule=fee_schedule,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
        markout_horizons_ms=markout_horizons_ms,
        passive_fill_horizon_ms=passive_fill_horizon_ms,
        passive_fill_probability_weight=passive_fill_probability_weight,
    )


def analyze_entry_edges_many(
    *,
    record_dirs: list[str | Path],
    symbol: str,
    tick_size: float,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> EntryEdgeSummary:
    spreads: list[float] = []
    mids: list[float] = []
    raw_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    net_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    expected_net_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    action_counts: Counter[str] = Counter()

    for record_dir in record_dirs:
        record_path = Path(record_dir)
        features = load_ndjson(record_path / "features.ndjson")
        decisions = load_ndjson(record_path / "decisions.ndjson")
        paired_count = min(len(features), len(decisions))
        if paired_count <= 0:
            continue
        features = features[:paired_count]
        decisions = decisions[:paired_count]
        timestamps = [int(row["ts"]) for row in features if row.get("ts") is not None and row.get("mid") is not None]
        dir_mids = [float(row["mid"]) for row in features if row.get("ts") is not None and row.get("mid") is not None]
        if not timestamps or not dir_mids:
            continue
        dir_spreads = [float(row["spread_ticks"]) for row in features if row.get("spread_ticks") is not None]
        spreads.extend(dir_spreads)
        mids.extend(dir_mids)
        _accumulate_entry_edges(
            features=features,
            decisions=decisions,
            timestamps=timestamps,
            mids=dir_mids,
            tick_size=tick_size,
            fee_schedule=fee_schedule,
            aggressive_slippage_ticks=aggressive_slippage_ticks,
            markout_horizons_ms=markout_horizons_ms,
            passive_fill_horizon_ms=passive_fill_horizon_ms,
            passive_fill_probability_weight=passive_fill_probability_weight,
            raw_markouts=raw_markouts,
            net_markouts=net_markouts,
            expected_net_markouts=expected_net_markouts,
            action_counts=action_counts,
        )

    return _build_summary(
        symbol=symbol,
        markout_horizons_ms=markout_horizons_ms,
        action_counts=action_counts,
        raw_markouts=raw_markouts,
        net_markouts=net_markouts,
        expected_net_markouts=expected_net_markouts,
        spreads=spreads,
        mids=mids,
    )


def analyze_policy_from_features(
    *,
    record_dir: str | Path,
    cfg: StrategyConfig,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> PolicyFeatureSummary:
    return analyze_policy_from_features_many(
        record_dirs=[record_dir],
        cfg=cfg,
        fee_schedule=fee_schedule,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
        markout_horizons_ms=markout_horizons_ms,
        passive_fill_horizon_ms=passive_fill_horizon_ms,
        passive_fill_probability_weight=passive_fill_probability_weight,
    )


def analyze_policy_from_features_with_recv_time_freshness(
    *,
    record_dir: str | Path,
    cfg: StrategyConfig,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> PolicyFeatureSummary:
    return analyze_policy_from_features_with_recv_time_freshness_many(
        record_dirs=[record_dir],
        cfg=cfg,
        fee_schedule=fee_schedule,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
        markout_horizons_ms=markout_horizons_ms,
        passive_fill_horizon_ms=passive_fill_horizon_ms,
        passive_fill_probability_weight=passive_fill_probability_weight,
    )


def analyze_policy_from_features_with_recv_time_freshness_many(
    *,
    record_dirs: list[str | Path],
    cfg: StrategyConfig,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> PolicyFeatureSummary:
    adjusted_record_rows: list[list[dict]] = []
    for record_dir in record_dirs:
        record_path = Path(record_dir)
        features_path = record_path / "features.ndjson"
        market_path = record_path / "market.ndjson"
        if not features_path.exists() or not market_path.exists():
            continue
        features = load_ndjson(features_path)
        if not features:
            continue
        market_iter = iter_ndjson(market_path)
        adjusted_rows: list[dict] = []
        for feat in features:
            try:
                market_row = next(market_iter)
            except StopIteration:
                break
            adjusted_rows.append(_adjust_feature_row_for_recv_time_freshness(feat, market_row, stale_after_ms=cfg.stale_after_ms))
        if cfg.max_spread_over_recent_median > 0.0:
            adjusted_rows = _annotate_recent_median_spread_ticks(adjusted_rows, window_ms=cfg.recent_spread_window_ms)
        adjusted_record_rows.append(adjusted_rows)

    return _analyze_policy_from_feature_rows_many(
        feature_row_groups=adjusted_record_rows,
        cfg=cfg,
        fee_schedule=fee_schedule,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
        markout_horizons_ms=markout_horizons_ms,
        passive_fill_horizon_ms=passive_fill_horizon_ms,
        passive_fill_probability_weight=passive_fill_probability_weight,
    )


def analyze_policy_from_market(
    *,
    record_dir: str | Path,
    cfg: StrategyConfig,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> PolicyFeatureSummary:
    return analyze_policy_from_market_many(
        record_dirs=[record_dir],
        cfg=cfg,
        fee_schedule=fee_schedule,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
        markout_horizons_ms=markout_horizons_ms,
        passive_fill_horizon_ms=passive_fill_horizon_ms,
        passive_fill_probability_weight=passive_fill_probability_weight,
    )


def analyze_policy_from_market_many(
    *,
    record_dirs: list[str | Path],
    cfg: StrategyConfig,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> PolicyFeatureSummary:
    spreads: list[float] = []
    mids: list[float] = []
    raw_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    net_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    expected_net_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    entry_action_counts: Counter[str] = Counter()
    action_counts: Counter[str] = Counter()
    regime_counts: Counter[str] = Counter()
    evaluations = 0
    max_score_long = 0.0
    max_score_short = 0.0

    for record_dir in record_dirs:
        record_path = Path(record_dir)
        market_path = record_path / "market.ndjson"
        if not market_path.exists():
            continue

        engine = StrategyEngine(cfg)
        entry_features: list[dict] = []
        generated_decisions: list[dict] = []
        timestamps: list[int] = []
        dir_mids: list[float] = []
        dir_spreads: list[float] = []

        saw_row = False
        for record in iter_ndjson(market_path):
            saw_row = True
            stream = str(record.get("stream") or "")
            data = dict(record.get("data") or {})
            if stream == "book_snapshot":
                evaluation = engine.on_book_snapshot(_book_snapshot_from_row(data))
            elif stream == "trade":
                evaluation = engine.on_trade(_trade_from_row(data))
            else:
                continue

            feat = evaluation.feature_snapshot
            decision = evaluation.decision
            action_counts[decision.action] += 1
            regime_counts[decision.regime] += 1
            max_score_long = max(max_score_long, decision.score_long)
            max_score_short = max(max_score_short, decision.score_short)
            evaluations += 1

            if feat.mid is not None and feat.ts is not None:
                timestamps.append(int(feat.ts))
                dir_mids.append(float(feat.mid))
            if feat.spread_ticks is not None:
                dir_spreads.append(float(feat.spread_ticks))
            if decision.action in ENTRY_ACTIONS:
                entry_features.append(_feature_row_from_snapshot(feat))
                generated_decisions.append(
                    {
                        "action": decision.action,
                        "regime": decision.regime,
                        "score_long": decision.score_long,
                        "score_short": decision.score_short,
                    }
                )

        if not saw_row or not timestamps or not dir_mids:
            continue
        spreads.extend(dir_spreads)
        mids.extend(dir_mids)
        _accumulate_entry_edges(
            features=entry_features,
            decisions=generated_decisions,
            timestamps=timestamps,
            mids=dir_mids,
            tick_size=cfg.tick_size,
            fee_schedule=fee_schedule,
            aggressive_slippage_ticks=aggressive_slippage_ticks,
            markout_horizons_ms=markout_horizons_ms,
            passive_fill_horizon_ms=passive_fill_horizon_ms,
            passive_fill_probability_weight=passive_fill_probability_weight,
            raw_markouts=raw_markouts,
            net_markouts=net_markouts,
            expected_net_markouts=expected_net_markouts,
            action_counts=entry_action_counts,
        )

    entry_summary = _build_summary(
        symbol=cfg.symbol,
        markout_horizons_ms=markout_horizons_ms,
        action_counts=entry_action_counts,
        raw_markouts=raw_markouts,
        net_markouts=net_markouts,
        expected_net_markouts=expected_net_markouts,
        spreads=spreads,
        mids=mids,
    )
    return PolicyFeatureSummary(
        symbol=cfg.symbol,
        evaluations=evaluations,
        action_counts=dict(action_counts),
        regime_counts=dict(regime_counts),
        max_score_long=max_score_long,
        max_score_short=max_score_short,
        entry_summary=entry_summary,
    )


def analyze_policy_from_features_many(
    *,
    record_dirs: list[str | Path],
    cfg: StrategyConfig,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float = 0.0,
    markout_horizons_ms: tuple[int, ...] = DEFAULT_MARKOUT_HORIZONS_MS,
    passive_fill_horizon_ms: int = 2_000,
    passive_fill_probability_weight: bool = True,
) -> PolicyFeatureSummary:
    feature_row_groups: list[list[dict]] = []
    for record_dir in record_dirs:
        record_path = Path(record_dir)
        features = load_ndjson(record_path / "features.ndjson")
        if not features:
            continue
        if cfg.max_spread_over_recent_median > 0.0:
            features = _annotate_recent_median_spread_ticks(features, window_ms=cfg.recent_spread_window_ms)
        feature_row_groups.append(features)
    return _analyze_policy_from_feature_rows_many(
        feature_row_groups=feature_row_groups,
        cfg=cfg,
        fee_schedule=fee_schedule,
        aggressive_slippage_ticks=aggressive_slippage_ticks,
        markout_horizons_ms=markout_horizons_ms,
        passive_fill_horizon_ms=passive_fill_horizon_ms,
        passive_fill_probability_weight=passive_fill_probability_weight,
    )


def _accumulate_entry_edges(
    *,
    features: list[dict],
    decisions: list[dict],
    timestamps: list[int],
    mids: list[float],
    tick_size: float,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float,
    markout_horizons_ms: tuple[int, ...],
    passive_fill_horizon_ms: int,
    passive_fill_probability_weight: bool,
    raw_markouts: dict[int, list[float]],
    net_markouts: dict[int, list[float]],
    expected_net_markouts: dict[int, list[float]],
    action_counts: Counter[str],
) -> None:
    for feat, decision in zip(features, decisions, strict=True):
        action = str(decision.get("action") or "")
        if action not in ENTRY_ACTIONS:
            continue
        ts = feat.get("ts")
        decision_mid = feat.get("mid")
        if ts is None or decision_mid is None:
            continue

        ts = int(ts)
        decision_mid = float(decision_mid)
        is_long = action.startswith("LONG")
        is_passive = action.endswith("PASSIVE")
        spread_ticks = float(feat.get("spread_ticks") or 0.0)

        entry_ts = ts
        entry_mid = decision_mid
        probability_weight = 1.0
        if is_passive:
            fill_eta_ms = _passive_fill_eta_ms(feat, is_long=is_long)
            fill_probability = _passive_fill_probability(feat, is_long=is_long)
            if fill_eta_ms is None or not math.isfinite(fill_eta_ms) or fill_eta_ms < 0 or fill_eta_ms > passive_fill_horizon_ms:
                continue
            future_entry_mid = _mid_at_or_after(timestamps, mids, ts + int(fill_eta_ms))
            if future_entry_mid is None:
                continue
            entry_ts = ts + int(fill_eta_ms)
            entry_mid = future_entry_mid
            probability_weight = fill_probability if passive_fill_probability_weight else 1.0

        fee_ticks = _fee_ticks(
            reference_mid=decision_mid,
            fee_bps=fee_schedule.maker_fee_bps if is_passive else fee_schedule.taker_fee_bps,
            tick_size=tick_size,
        )
        entry_cost_ticks = fee_ticks if is_passive else spread_ticks + fee_ticks + aggressive_slippage_ticks

        horizon_values = 0
        for horizon_ms in markout_horizons_ms:
            target_ts = ts + horizon_ms
            if target_ts < entry_ts:
                continue
            future_mid = _mid_at_or_after(timestamps, mids, target_ts)
            if future_mid is None:
                continue
            raw_ticks = (future_mid - entry_mid) / max(tick_size, 1e-12)
            directional_ticks = raw_ticks if is_long else -raw_ticks
            net_ticks = directional_ticks - entry_cost_ticks
            raw_markouts[horizon_ms].append(directional_ticks)
            net_markouts[horizon_ms].append(net_ticks)
            expected_net_markouts[horizon_ms].append(net_ticks * probability_weight)
            horizon_values += 1

        if horizon_values > 0:
            action_counts[action] += 1


def _build_summary(
    *,
    symbol: str,
    markout_horizons_ms: tuple[int, ...],
    action_counts: Counter[str],
    raw_markouts: dict[int, list[float]],
    net_markouts: dict[int, list[float]],
    expected_net_markouts: dict[int, list[float]],
    spreads: list[float],
    mids: list[float],
) -> EntryEdgeSummary:
    if not mids:
        return EntryEdgeSummary(
            symbol=symbol,
            entry_count=0,
            action_counts={},
            horizon_sample_counts={horizon: 0 for horizon in markout_horizons_ms},
            avg_raw_ticks={horizon: 0.0 for horizon in markout_horizons_ms},
            avg_net_ticks={horizon: 0.0 for horizon in markout_horizons_ms},
            avg_expected_net_ticks={horizon: 0.0 for horizon in markout_horizons_ms},
            net_positive_rate={horizon: 0.0 for horizon in markout_horizons_ms},
            median_spread_ticks=statistics.median(spreads) if spreads else 0.0,
            mean_spread_ticks=statistics.fmean(spreads) if spreads else 0.0,
            median_mid=0.0,
            mean_mid=0.0,
        )
    entry_count = sum(action_counts.values())
    return EntryEdgeSummary(
        symbol=symbol,
        entry_count=entry_count,
        action_counts=dict(action_counts),
        horizon_sample_counts={horizon: len(values) for horizon, values in net_markouts.items()},
        avg_raw_ticks={horizon: _average(values) for horizon, values in raw_markouts.items()},
        avg_net_ticks={horizon: _average(values) for horizon, values in net_markouts.items()},
        avg_expected_net_ticks={horizon: _average(values) for horizon, values in expected_net_markouts.items()},
        net_positive_rate={
            horizon: (sum(1 for value in values if value > 0) / len(values)) if values else 0.0
            for horizon, values in net_markouts.items()
        },
        median_spread_ticks=statistics.median(spreads) if spreads else 0.0,
        mean_spread_ticks=statistics.fmean(spreads) if spreads else 0.0,
        median_mid=statistics.median(mids),
        mean_mid=statistics.fmean(mids),
    )


def _average(values: list[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def _feature_snapshot_from_row(row: dict, *, symbol: str) -> FeatureSnapshot:
    allowed = {field.name for field in fields(FeatureSnapshot)}
    kwargs = {key: value for key, value in row.items() if key in allowed}
    kwargs["symbol"] = str(kwargs.get("symbol") or symbol)
    kwargs["ts"] = int(kwargs.get("ts") or 0)
    return FeatureSnapshot(**kwargs)


def _adjust_feature_row_for_recv_time_freshness(feature_row: dict, market_row: dict, *, stale_after_ms: float) -> dict:
    adjusted = dict(feature_row)
    event = dict(market_row.get("data") or {})
    event_recv_ts = event.get("recv_ts")
    event_exchange_ts = event.get("exchange_ts", feature_row.get("ts"))
    old_latency = feature_row.get("latency_ms")

    if old_latency is None or event_recv_ts is None or event_exchange_ts is None:
        return adjusted

    exchange_to_recv_delta = float(event_recv_ts) - float(event_exchange_ts)
    new_latency = max(0.0, float(old_latency) + exchange_to_recv_delta)
    adjusted["latency_ms"] = new_latency

    best_bid = adjusted.get("best_bid")
    best_ask = adjusted.get("best_ask")
    spread_ticks = adjusted.get("spread_ticks")
    structural_stale = (
        best_bid is None
        or best_ask is None
        or spread_ticks is None
        or (float(spread_ticks) <= 0.0)
    )
    adjusted["stale"] = bool(structural_stale or new_latency > stale_after_ms)
    return adjusted


def _annotate_recent_median_spread_ticks(features: list[dict], *, window_ms: int) -> list[dict]:
    if window_ms <= 0:
        return [dict(row) for row in features]

    window: deque[tuple[int, float]] = deque()
    sorted_spreads: list[float] = []
    adjusted_rows: list[dict] = []

    for row in features:
        adjusted = dict(row)
        ts = adjusted.get("ts")
        spread_ticks = adjusted.get("spread_ticks")

        if ts is None:
            adjusted_rows.append(adjusted)
            continue

        threshold = int(ts) - window_ms
        while window and window[0][0] < threshold:
            _, old_spread = window.popleft()
            idx = bisect_left(sorted_spreads, old_spread)
            if idx < len(sorted_spreads):
                sorted_spreads.pop(idx)

        if spread_ticks is not None:
            spread_value = float(spread_ticks)
            window.append((int(ts), spread_value))
            sorted_spreads.insert(bisect_left(sorted_spreads, spread_value), spread_value)

        if sorted_spreads:
            mid = len(sorted_spreads) // 2
            if len(sorted_spreads) % 2 == 1:
                adjusted["recent_median_spread_ticks"] = sorted_spreads[mid]
            else:
                adjusted["recent_median_spread_ticks"] = (sorted_spreads[mid - 1] + sorted_spreads[mid]) / 2.0

        adjusted_rows.append(adjusted)

    return adjusted_rows


def _analyze_policy_from_feature_rows_many(
    *,
    feature_row_groups: list[list[dict]],
    cfg: StrategyConfig,
    fee_schedule: FeeSchedule,
    aggressive_slippage_ticks: float,
    markout_horizons_ms: tuple[int, ...],
    passive_fill_horizon_ms: int,
    passive_fill_probability_weight: bool,
) -> PolicyFeatureSummary:
    spreads: list[float] = []
    mids: list[float] = []
    raw_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    net_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    expected_net_markouts: dict[int, list[float]] = {horizon: [] for horizon in markout_horizons_ms}
    entry_action_counts: Counter[str] = Counter()
    action_counts: Counter[str] = Counter()
    regime_counts: Counter[str] = Counter()
    evaluations = 0
    max_score_long = 0.0
    max_score_short = 0.0

    regime_classifier = RegimeClassifier(cfg)
    signal_engine = SignalEngine(cfg)

    for features in feature_row_groups:
        timestamps = [int(row["ts"]) for row in features if row.get("ts") is not None and row.get("mid") is not None]
        dir_mids = [float(row["mid"]) for row in features if row.get("ts") is not None and row.get("mid") is not None]
        if not timestamps or not dir_mids:
            continue
        dir_spreads = [float(row["spread_ticks"]) for row in features if row.get("spread_ticks") is not None]
        spreads.extend(dir_spreads)
        mids.extend(dir_mids)

        generated_decisions: list[dict] = []
        for row in features:
            feat = _feature_snapshot_from_row(row, symbol=cfg.symbol)
            feat.regime = regime_classifier.classify(feat)
            decision = signal_engine.decide(feat)
            action_counts[decision.action] += 1
            regime_counts[decision.regime] += 1
            max_score_long = max(max_score_long, decision.score_long)
            max_score_short = max(max_score_short, decision.score_short)
            generated_decisions.append(
                {
                    "action": decision.action,
                    "regime": decision.regime,
                    "score_long": decision.score_long,
                    "score_short": decision.score_short,
                }
            )
        evaluations += len(generated_decisions)

        _accumulate_entry_edges(
            features=features,
            decisions=generated_decisions,
            timestamps=timestamps,
            mids=dir_mids,
            tick_size=cfg.tick_size,
            fee_schedule=fee_schedule,
            aggressive_slippage_ticks=aggressive_slippage_ticks,
            markout_horizons_ms=markout_horizons_ms,
            passive_fill_horizon_ms=passive_fill_horizon_ms,
            passive_fill_probability_weight=passive_fill_probability_weight,
            raw_markouts=raw_markouts,
            net_markouts=net_markouts,
            expected_net_markouts=expected_net_markouts,
            action_counts=entry_action_counts,
        )

    entry_summary = _build_summary(
        symbol=cfg.symbol,
        markout_horizons_ms=markout_horizons_ms,
        action_counts=entry_action_counts,
        raw_markouts=raw_markouts,
        net_markouts=net_markouts,
        expected_net_markouts=expected_net_markouts,
        spreads=spreads,
        mids=mids,
    )
    return PolicyFeatureSummary(
        symbol=cfg.symbol,
        evaluations=evaluations,
        action_counts=dict(action_counts),
        regime_counts=dict(regime_counts),
        max_score_long=max_score_long,
        max_score_short=max_score_short,
        entry_summary=entry_summary,
    )


def _feature_row_from_snapshot(feat: FeatureSnapshot) -> dict:
    return {field.name: getattr(feat, field.name) for field in fields(FeatureSnapshot)}


def _book_snapshot_from_row(data: dict) -> BookSnapshot:
    return BookSnapshot(
        symbol=str(data["symbol"]),
        bids=[(float(price), float(qty)) for price, qty in data["bids"]],
        asks=[(float(price), float(qty)) for price, qty in data["asks"]],
        seq=int(data["seq"]),
        exchange_ts=int(data["exchange_ts"]),
        recv_ts=int(data["recv_ts"]),
        mono_ts=int(data.get("mono_ts", data["recv_ts"])),
    )


def _trade_from_row(data: dict) -> TradePrint:
    side = data.get("side")
    return TradePrint(
        symbol=str(data["symbol"]),
        price=float(data["price"]),
        qty=float(data["qty"]),
        side=str(side) if side is not None else None,
        exchange_ts=int(data["exchange_ts"]),
        recv_ts=int(data["recv_ts"]),
        mono_ts=int(data.get("mono_ts", data["recv_ts"])),
    )


def _fee_ticks(*, reference_mid: float, fee_bps: float, tick_size: float) -> float:
    return (fee_bps / 10_000.0) * reference_mid / max(tick_size, 1e-12)


def _mid_at_or_after(timestamps: list[int], mids: list[float], target_ts: int) -> float | None:
    idx = bisect_left(timestamps, target_ts)
    if idx >= len(timestamps):
        return None
    return mids[idx]


def _passive_fill_eta_ms(feature_row: dict, *, is_long: bool) -> float | None:
    key = "fill_eta_bid1_ms" if is_long else "fill_eta_ask1_ms"
    value = feature_row.get(key)
    return float(value) if value is not None else None


def _passive_fill_probability(feature_row: dict, *, is_long: bool) -> float:
    key = "fill_prob_bid1_2s" if is_long else "fill_prob_ask1_2s"
    value = feature_row.get(key)
    if value is None:
        return 0.0
    return max(0.0, min(1.0, float(value)))
