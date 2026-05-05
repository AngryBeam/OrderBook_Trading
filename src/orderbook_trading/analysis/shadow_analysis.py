"""Score-bucket and threshold-sweep analysis over replay results."""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from dataclasses import asdict, dataclass
from itertools import product

from orderbook_trading.replay.replay_engine import ReplayConfig, ReplayDecisionMarkout, ReplayEngine, ReplayResult
from orderbook_trading.settings import StrategyConfig


DEFAULT_SCORE_BUCKETS: tuple[tuple[float, float, str], ...] = (
    (-1_000_000.0, 0.0, "<0.0"),
    (0.0, 0.5, "0.0-0.5"),
    (0.5, 1.0, "0.5-1.0"),
    (1.0, 1.2, "1.0-1.2"),
    (1.2, 1.5, "1.2-1.5"),
    (1.5, 2.0, "1.5-2.0"),
    (2.0, 1_000_000.0, ">=2.0"),
)


def summarize_replay(result: ReplayResult) -> dict:
    action_counts = Counter(trace.action for trace in result.traces)
    regime_counts = Counter(trace.regime for trace in result.traces)
    decision_breakdown = _summarize_decision_markouts(result.decisions)
    return {
        "evaluations": result.evaluations,
        "trace_count": len(result.traces),
        "entry_count": len(result.decisions),
        "action_counts": dict(action_counts),
        "regime_counts": dict(regime_counts),
        "entry_markouts": decision_breakdown,
        "summary": result.summary,
    }


def combine_replay_results(results: list[ReplayResult]) -> ReplayResult:
    traces = [trace for result in results for trace in result.traces]
    decisions = [decision for result in results for decision in result.decisions]
    return ReplayResult(
        evaluations=sum(result.evaluations for result in results),
        traces=traces,
        decisions=decisions,
        summary=_summarize_replay_markouts(decisions),
    )


def compute_score_bucket_analysis(
    result: ReplayResult,
    cfg: StrategyConfig,
    *,
    horizons_ms: tuple[int, ...] = (100, 500, 1_000, 2_000),
) -> dict:
    timestamps = [trace.ts for trace in result.traces]
    mids = [trace.reference_mid for trace in result.traces]
    side_buckets: dict[str, dict[str, dict[int, list[float]]]] = {
        "long": {label: {horizon: [] for horizon in horizons_ms} for _, _, label in DEFAULT_SCORE_BUCKETS},
        "short": {label: {horizon: [] for horizon in horizons_ms} for _, _, label in DEFAULT_SCORE_BUCKETS},
    }
    bucket_counts: dict[str, dict[str, int]] = {
        "long": {label: 0 for _, _, label in DEFAULT_SCORE_BUCKETS},
        "short": {label: 0 for _, _, label in DEFAULT_SCORE_BUCKETS},
    }

    for trace in result.traces:
        long_label = _score_bucket_label(trace.score_long)
        short_label = _score_bucket_label(trace.score_short)
        bucket_counts["long"][long_label] += 1
        bucket_counts["short"][short_label] += 1
        for horizon in horizons_ms:
            idx = bisect_left(timestamps, trace.ts + horizon)
            if idx >= len(mids):
                continue
            raw_ticks = (mids[idx] - trace.reference_mid) / max(cfg.tick_size, 1e-12)
            side_buckets["long"][long_label][horizon].append(raw_ticks)
            side_buckets["short"][short_label][horizon].append(-raw_ticks)

    report: dict[str, dict[str, dict[str, float | int]]] = {"long": {}, "short": {}}
    for side, buckets in side_buckets.items():
        for label, horizon_map in buckets.items():
            flat_values = [value for values in horizon_map.values() for value in values]
            report[side][label] = {
                "count": bucket_counts[side][label],
                **{
                    f"avg_{horizon}ms_ticks": float(sum(values) / len(values)) if values else 0.0
                    for horizon, values in horizon_map.items()
                },
                **{
                    f"positive_rate_{horizon}ms": float(sum(1 for value in values if value > 0) / len(values)) if values else 0.0
                    for horizon, values in horizon_map.items()
                },
            }
    return report


@dataclass(frozen=True)
class TunedConfigResult:
    objective: float
    entry_count: int
    avg_net_500ms: float
    avg_net_1000ms: float
    avg_raw_500ms: float
    avg_raw_1000ms: float
    config: dict


def sweep_strategy_configs(
    *,
    path: str,
    base_cfg: StrategyConfig,
    candidate_values: dict[str, list[float]],
    min_entries: int = 10,
    replay_cfg: ReplayConfig | None = None,
) -> list[TunedConfigResult]:
    keys = sorted(candidate_values)
    ranked: list[TunedConfigResult] = []
    for values in product(*(candidate_values[key] for key in keys)):
        cfg_kwargs = {key: value for key, value in zip(keys, values, strict=True)}
        cfg = StrategyConfig(**{**asdict(base_cfg), **cfg_kwargs})
        result = ReplayEngine(cfg, replay_cfg).run(path)
        if len(result.decisions) < min_entries:
            continue
        avg_net_500 = _average_decision_horizon(result.decisions, "net_markouts_ticks", 500)
        avg_net_1000 = _average_decision_horizon(result.decisions, "net_markouts_ticks", 1_000)
        avg_raw_500 = _average_decision_horizon(result.decisions, "markouts_ticks", 500)
        avg_raw_1000 = _average_decision_horizon(result.decisions, "markouts_ticks", 1_000)
        objective = avg_net_1000 + 0.5 * avg_net_500
        ranked.append(
            TunedConfigResult(
                objective=objective,
                entry_count=len(result.decisions),
                avg_net_500ms=avg_net_500,
                avg_net_1000ms=avg_net_1000,
                avg_raw_500ms=avg_raw_500,
                avg_raw_1000ms=avg_raw_1000,
                config=cfg_kwargs,
            )
        )
    return sorted(ranked, key=lambda item: (item.objective, item.avg_net_1000ms, item.entry_count), reverse=True)


def _score_bucket_label(score: float) -> str:
    for lower, upper, label in DEFAULT_SCORE_BUCKETS:
        if lower <= score < upper:
            return label
    return DEFAULT_SCORE_BUCKETS[-1][2]


def _average_decision_horizon(decisions: list[ReplayDecisionMarkout], field_name: str, horizon_ms: int) -> float:
    values = [
        value
        for decision in decisions
        for key, value in getattr(decision, field_name).items()
        if key == horizon_ms and value is not None
    ]
    return float(sum(values) / len(values)) if values else 0.0


def _summarize_replay_markouts(decisions: list[ReplayDecisionMarkout]) -> dict[str, dict[int, float]]:
    summary: dict[str, dict[int, float]] = {}
    for field_name in (
        "markouts_ticks",
        "net_markouts_ticks",
        "expected_markouts_ticks",
        "expected_net_markouts_ticks",
    ):
        field_summary: dict[int, float] = {}
        for horizon in (100, 500, 1_000, 2_000):
            field_summary[horizon] = _average_decision_horizon(decisions, field_name, horizon)
        summary[field_name] = field_summary
    return summary


def _summarize_decision_markouts(decisions: list[ReplayDecisionMarkout]) -> dict[str, dict[str, float | int]]:
    grouped: dict[str, list[ReplayDecisionMarkout]] = {}
    for decision in decisions:
        grouped.setdefault(decision.action, []).append(decision)
    return {
        action: {
            "count": len(items),
            "avg_raw_100ms": _average_decision_horizon(items, "markouts_ticks", 100),
            "avg_raw_500ms": _average_decision_horizon(items, "markouts_ticks", 500),
            "avg_raw_1000ms": _average_decision_horizon(items, "markouts_ticks", 1_000),
            "avg_net_100ms": _average_decision_horizon(items, "net_markouts_ticks", 100),
            "avg_net_500ms": _average_decision_horizon(items, "net_markouts_ticks", 500),
            "avg_net_1000ms": _average_decision_horizon(items, "net_markouts_ticks", 1_000),
            "avg_expected_net_100ms": _average_decision_horizon(items, "expected_net_markouts_ticks", 100),
            "avg_expected_net_500ms": _average_decision_horizon(items, "expected_net_markouts_ticks", 500),
            "avg_expected_net_1000ms": _average_decision_horizon(items, "expected_net_markouts_ticks", 1_000),
        }
        for action, items in grouped.items()
    }
