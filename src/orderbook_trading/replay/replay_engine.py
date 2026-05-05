"""Deterministic replay over recorded market events."""

from __future__ import annotations

import json
import math
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path

from orderbook_trading.core.types import BookSnapshot, TradePrint
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.strategy_engine import StrategyEngine


ENTRY_ACTIONS = {"LONG_PASSIVE", "LONG_AGGRESSIVE", "SHORT_PASSIVE", "SHORT_AGGRESSIVE"}


@dataclass(frozen=True)
class ReplayConfig:
    latency_ms: int = 0
    maker_fee_bps: float = 0.0
    taker_fee_bps: float = 0.0
    aggressive_slippage_ticks: float = 0.0
    markout_horizons_ms: tuple[int, ...] = (100, 500, 1_000, 2_000)
    passive_fill_horizon_ms: int = 2_000
    passive_fill_probability_weight: bool = True


@dataclass(frozen=True)
class ReplayDecisionMarkout:
    ts: int
    entry_ts: int | None
    action: str
    reference_mid: float
    entry_mid: float | None
    score_long: float
    score_short: float
    fill_eta_ms: float | None
    fill_probability: float | None
    markouts_ticks: dict[int, float | None]
    net_markouts_ticks: dict[int, float | None]
    expected_markouts_ticks: dict[int, float | None]
    expected_net_markouts_ticks: dict[int, float | None]


@dataclass(frozen=True)
class ReplayTrace:
    ts: int
    reference_mid: float
    regime: str
    action: str
    score_long: float
    score_short: float
    spread_ticks: float
    fill_eta_bid1_ms: float | None
    fill_eta_ask1_ms: float | None
    fill_prob_bid1_2s: float | None
    fill_prob_ask1_2s: float | None


@dataclass(frozen=True)
class ReplayResult:
    evaluations: int
    traces: list[ReplayTrace]
    decisions: list[ReplayDecisionMarkout]
    summary: dict[str, dict[int, float]]


class ReplayEngine:
    """Replay a recording directory and recompute deterministic decisions."""

    def __init__(self, cfg: StrategyConfig, replay_cfg: ReplayConfig | None = None):
        self.cfg = cfg
        self.replay_cfg = replay_cfg or ReplayConfig()

    def run(self, path: str | Path) -> ReplayResult:
        market_path = Path(path) / "market.ndjson"
        if not market_path.exists():
            raise FileNotFoundError(f"Missing {market_path}")

        engine = StrategyEngine(self.cfg)
        evaluations = 0
        mids: list[tuple[int, float]] = []
        traces: list[ReplayTrace] = []
        markout_inputs: list[tuple[int, str, float, float, float, float, float | None, float | None]] = []

        for record in self._read_ndjson(market_path):
            stream = str(record.get("stream") or "")
            data = dict(record.get("data") or {})
            if stream == "book_snapshot":
                snapshot = self._build_book_snapshot(data)
                evaluation = engine.on_book_snapshot(snapshot)
                evaluations += 1
                if evaluation.feature_snapshot.mid is not None:
                    reference_mid = evaluation.feature_snapshot.mid
                    mids.append((snapshot.exchange_ts, reference_mid))
                    traces.append(
                        ReplayTrace(
                            ts=snapshot.exchange_ts,
                            reference_mid=reference_mid,
                            regime=evaluation.decision.regime,
                            action=evaluation.decision.action,
                            score_long=evaluation.decision.score_long,
                            score_short=evaluation.decision.score_short,
                            spread_ticks=evaluation.feature_snapshot.spread_ticks or 0.0,
                            fill_eta_bid1_ms=evaluation.feature_snapshot.fill_eta_bid1_ms,
                            fill_eta_ask1_ms=evaluation.feature_snapshot.fill_eta_ask1_ms,
                            fill_prob_bid1_2s=evaluation.feature_snapshot.fill_prob_bid1_2s,
                            fill_prob_ask1_2s=evaluation.feature_snapshot.fill_prob_ask1_2s,
                        )
                    )
                    if evaluation.decision.action in ENTRY_ACTIONS:
                        spread_ticks = evaluation.feature_snapshot.spread_ticks or 0.0
                        is_long = evaluation.decision.action.startswith("LONG")
                        markout_inputs.append(
                            (
                                snapshot.exchange_ts,
                                evaluation.decision.action,
                                evaluation.feature_snapshot.mid,
                                evaluation.decision.score_long,
                                evaluation.decision.score_short,
                                spread_ticks,
                                evaluation.feature_snapshot.fill_eta_bid1_ms if is_long else evaluation.feature_snapshot.fill_eta_ask1_ms,
                                evaluation.feature_snapshot.fill_prob_bid1_2s if is_long else evaluation.feature_snapshot.fill_prob_ask1_2s,
                            )
                        )
                continue

            if stream == "trade":
                trade = self._build_trade(data)
                engine.on_trade(trade)
                evaluations += 1

        decisions = [
            self._compute_markout(
                mids,
                ts=ts,
                action=action,
                reference_mid=reference_mid,
                score_long=score_long,
                score_short=score_short,
                spread_ticks=spread_ticks,
                fill_eta_ms=fill_eta_ms,
                fill_probability=fill_probability,
            )
            for ts, action, reference_mid, score_long, score_short, spread_ticks, fill_eta_ms, fill_probability in markout_inputs
        ]
        return ReplayResult(
            evaluations=evaluations,
            traces=traces,
            decisions=decisions,
            summary=self._summarize(decisions),
        )

    @staticmethod
    def _read_ndjson(path: Path) -> list[dict]:
        rows: list[dict] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows

    def _build_book_snapshot(self, data: dict) -> BookSnapshot:
        exchange_ts = int(data["exchange_ts"])
        recv_ts = exchange_ts + self.replay_cfg.latency_ms
        return BookSnapshot(
            symbol=str(data["symbol"]),
            bids=[(float(price), float(qty)) for price, qty in data["bids"]],
            asks=[(float(price), float(qty)) for price, qty in data["asks"]],
            seq=int(data["seq"]),
            exchange_ts=exchange_ts,
            recv_ts=recv_ts,
            mono_ts=int(data.get("mono_ts", recv_ts)),
        )

    def _build_trade(self, data: dict) -> TradePrint:
        exchange_ts = int(data["exchange_ts"])
        recv_ts = exchange_ts + self.replay_cfg.latency_ms
        side = data.get("side")
        return TradePrint(
            symbol=str(data["symbol"]),
            price=float(data["price"]),
            qty=float(data["qty"]),
            side=str(side) if side is not None else None,
            exchange_ts=exchange_ts,
            recv_ts=recv_ts,
            mono_ts=int(data.get("mono_ts", recv_ts)),
        )

    def _compute_markout(
        self,
        mids: list[tuple[int, float]],
        *,
        ts: int,
        action: str,
        reference_mid: float,
        score_long: float,
        score_short: float,
        spread_ticks: float,
        fill_eta_ms: float | None,
        fill_probability: float | None,
    ) -> ReplayDecisionMarkout:
        timestamps = [item[0] for item in mids]
        is_long = action.startswith("LONG")
        is_passive = action.endswith("PASSIVE")
        fee_ticks = self._fee_ticks(reference_mid, maker=is_passive)
        entry_cost_ticks = fee_ticks if is_passive else spread_ticks + fee_ticks + self.replay_cfg.aggressive_slippage_ticks
        realized_fill_probability = max(0.0, min(1.0, float(fill_probability))) if fill_probability is not None else 0.0
        entry_ts = ts
        entry_mid = reference_mid
        if is_passive:
            if fill_eta_ms is None or not math.isfinite(fill_eta_ms) or fill_eta_ms < 0 or fill_eta_ms > self.replay_cfg.passive_fill_horizon_ms:
                entry_ts = None
                entry_mid = None
            else:
                entry_ts = ts + int(fill_eta_ms)
                entry_mid = self._mid_at_or_after(mids, timestamps, entry_ts)

        markouts_ticks: dict[int, float | None] = {}
        net_markouts_ticks: dict[int, float | None] = {}
        expected_markouts_ticks: dict[int, float | None] = {}
        expected_net_markouts_ticks: dict[int, float | None] = {}
        for horizon_ms in self.replay_cfg.markout_horizons_ms:
            if entry_ts is None or entry_mid is None or ts + horizon_ms < entry_ts:
                markouts_ticks[horizon_ms] = None
                net_markouts_ticks[horizon_ms] = None
                expected_markouts_ticks[horizon_ms] = None
                expected_net_markouts_ticks[horizon_ms] = None
                continue
            future_mid = self._mid_at_or_after(mids, timestamps, ts + horizon_ms)
            if future_mid is None:
                markouts_ticks[horizon_ms] = None
                net_markouts_ticks[horizon_ms] = None
                expected_markouts_ticks[horizon_ms] = None
                expected_net_markouts_ticks[horizon_ms] = None
                continue
            raw_ticks = (future_mid - entry_mid) / max(self.cfg.tick_size, 1e-12)
            directional_ticks = raw_ticks if is_long else -raw_ticks
            markouts_ticks[horizon_ms] = directional_ticks
            net_markouts_ticks[horizon_ms] = directional_ticks - entry_cost_ticks
            expected_weight = realized_fill_probability if is_passive and self.replay_cfg.passive_fill_probability_weight else 1.0
            expected_markouts_ticks[horizon_ms] = directional_ticks * expected_weight
            expected_net_markouts_ticks[horizon_ms] = (directional_ticks - entry_cost_ticks) * expected_weight

        return ReplayDecisionMarkout(
            ts=ts,
            entry_ts=entry_ts,
            action=action,
            reference_mid=reference_mid,
            entry_mid=entry_mid,
            score_long=score_long,
            score_short=score_short,
            fill_eta_ms=fill_eta_ms,
            fill_probability=realized_fill_probability if is_passive else 1.0,
            markouts_ticks=markouts_ticks,
            net_markouts_ticks=net_markouts_ticks,
            expected_markouts_ticks=expected_markouts_ticks,
            expected_net_markouts_ticks=expected_net_markouts_ticks,
        )

    def _fee_ticks(self, reference_mid: float, *, maker: bool) -> float:
        bps = self.replay_cfg.maker_fee_bps if maker else self.replay_cfg.taker_fee_bps
        return (bps / 10_000.0) * reference_mid / max(self.cfg.tick_size, 1e-12)

    @staticmethod
    def _summarize(decisions: list[ReplayDecisionMarkout]) -> dict[str, dict[int, float]]:
        summary: dict[str, dict[int, float]] = {}
        for field_name in (
            "markouts_ticks",
            "net_markouts_ticks",
            "expected_markouts_ticks",
            "expected_net_markouts_ticks",
        ):
            field_summary: dict[int, float] = {}
            for horizon in (100, 500, 1_000, 2_000):
                values = [
                    value
                    for decision in decisions
                    for key, value in getattr(decision, field_name).items()
                    if key == horizon and value is not None
                ]
                field_summary[horizon] = float(sum(values) / len(values)) if values else 0.0
            summary[field_name] = field_summary
        return summary

    @staticmethod
    def _mid_at_or_after(mids: list[tuple[int, float]], timestamps: list[int], target_ts: int) -> float | None:
        idx = bisect_left(timestamps, target_ts)
        if idx >= len(mids):
            return None
        return mids[idx][1]
