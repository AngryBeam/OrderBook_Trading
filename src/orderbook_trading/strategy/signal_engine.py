"""Rule-based scoring and execution-mode selection."""

from __future__ import annotations

from dataclasses import dataclass
from math import tanh

from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.features.metrics import (
    bps_to_ticks,
    edge_aggressive_long,
    edge_aggressive_short,
    edge_passive_long,
    edge_passive_short,
)
from orderbook_trading.settings import StrategyConfig


@dataclass(frozen=True)
class SignalDecision:
    action: str
    score_long: float
    score_short: float
    regime: str
    reason_codes: list[str]


class SignalEngine:
    """Compute directional scores and select passive versus aggressive execution."""

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg

    def score_long(self, feat: FeatureSnapshot) -> tuple[float, list[str]]:
        score = 0.0
        reason_codes: list[str] = []
        if feat.imbalance_5 is not None:
            contribution = min(2.0, max(0.0, feat.imbalance_5 / max(self.cfg.imbalance_trigger, 1e-12)))
            score += 0.30 * contribution
            if contribution > 1.0:
                reason_codes.append("BOOK_PRESSURE")
        if feat.microprice_skew_ticks is not None:
            contribution = min(2.0, max(0.0, feat.microprice_skew_ticks / max(self.cfg.microprice_skew_trigger_ticks, 1e-12)))
            score += 0.20 * contribution
        if feat.ofi_500ms is not None:
            contribution = tanh(feat.ofi_500ms / max(self.cfg.ofi_scale, 1e-12))
            score += 0.20 * max(0.0, contribution)
            if contribution > 0.2:
                reason_codes.append("REAL_FLOW")
        if feat.avi_500ms is not None:
            contribution = min(2.0, max(0.0, feat.avi_500ms / max(self.cfg.avi_scale, 1e-12)))
            score += 0.15 * contribution
        if feat.etd_ask_1_3_ms is not None and feat.etd_bid_1_3_ms is not None:
            edge = max(-2.0, min(2.0, (feat.etd_bid_1_3_ms - feat.etd_ask_1_3_ms) / max(self.cfg.depletion_edge_scale_ms, 1e-12)))
            score += 0.10 * max(0.0, edge)
            if edge > 0.2:
                reason_codes.append("ASK_DEPLETING")
        spoof_penalty = max(feat.spoof_bid or 0.0, feat.spoof_ask or 0.0)
        absorption_penalty = feat.absorb_ask or 0.0
        score -= 0.10 * min(1.0, spoof_penalty)
        score -= 0.10 * min(1.0, absorption_penalty / max(self.cfg.absorption_threshold, 1e-12))
        if feat.nearest_lvn_above is not None:
            reason_codes.append("OPEN_PATH")
        return score, reason_codes

    def score_short(self, feat: FeatureSnapshot) -> tuple[float, list[str]]:
        score = 0.0
        reason_codes: list[str] = []
        if feat.imbalance_5 is not None:
            contribution = min(2.0, max(0.0, -feat.imbalance_5 / max(self.cfg.imbalance_trigger, 1e-12)))
            score += 0.30 * contribution
            if contribution > 1.0:
                reason_codes.append("BOOK_PRESSURE")
        if feat.microprice_skew_ticks is not None:
            contribution = min(2.0, max(0.0, -feat.microprice_skew_ticks / max(self.cfg.microprice_skew_trigger_ticks, 1e-12)))
            score += 0.20 * contribution
        if feat.ofi_500ms is not None:
            contribution = tanh(-feat.ofi_500ms / max(self.cfg.ofi_scale, 1e-12))
            score += 0.20 * max(0.0, contribution)
            if contribution > 0.2:
                reason_codes.append("REAL_FLOW")
        if feat.avi_500ms is not None:
            contribution = min(2.0, max(0.0, -feat.avi_500ms / max(self.cfg.avi_scale, 1e-12)))
            score += 0.15 * contribution
        if feat.etd_ask_1_3_ms is not None and feat.etd_bid_1_3_ms is not None:
            edge = max(-2.0, min(2.0, (feat.etd_ask_1_3_ms - feat.etd_bid_1_3_ms) / max(self.cfg.depletion_edge_scale_ms, 1e-12)))
            score += 0.10 * max(0.0, edge)
            if edge > 0.2:
                reason_codes.append("BID_DEPLETING")
        spoof_penalty = max(feat.spoof_bid or 0.0, feat.spoof_ask or 0.0)
        absorption_penalty = feat.absorb_bid or 0.0
        score -= 0.10 * min(1.0, spoof_penalty)
        score -= 0.10 * min(1.0, absorption_penalty / max(self.cfg.absorption_threshold, 1e-12))
        if feat.nearest_lvn_below is not None:
            reason_codes.append("OPEN_PATH")
        return score, reason_codes

    def long_setup(self, feat: FeatureSnapshot) -> bool:
        if self.cfg.setup_gate_mode == "flow_book":
            book_ok = (
                (feat.imbalance_5 or 0.0) > self.cfg.imbalance_trigger
                or (feat.microprice_skew_ticks or 0.0) > self.cfg.microprice_skew_trigger_ticks
            )
            flow_ok = (feat.ofi_500ms or 0.0) > 0.0 or (feat.avi_500ms or 0.0) > self.cfg.avi_trigger
            return book_ok and flow_ok
        return self._setup_condition_count(
            (feat.imbalance_5 or 0.0) > self.cfg.imbalance_trigger,
            (feat.microprice_skew_ticks or 0.0) > self.cfg.microprice_skew_trigger_ticks,
            (feat.ofi_500ms or 0.0) > 0.0,
            (feat.avi_500ms or 0.0) > self.cfg.avi_trigger,
        ) >= self._required_setup_conditions()

    def short_setup(self, feat: FeatureSnapshot) -> bool:
        if self.cfg.setup_gate_mode == "flow_book":
            book_ok = (
                (feat.imbalance_5 or 0.0) < -self.cfg.imbalance_trigger
                or (feat.microprice_skew_ticks or 0.0) < -self.cfg.microprice_skew_trigger_ticks
            )
            flow_ok = (feat.ofi_500ms or 0.0) < 0.0 or (feat.avi_500ms or 0.0) < -self.cfg.avi_trigger
            return book_ok and flow_ok
        return self._setup_condition_count(
            (feat.imbalance_5 or 0.0) < -self.cfg.imbalance_trigger,
            (feat.microprice_skew_ticks or 0.0) < -self.cfg.microprice_skew_trigger_ticks,
            (feat.ofi_500ms or 0.0) < 0.0,
            (feat.avi_500ms or 0.0) < -self.cfg.avi_trigger,
        ) >= self._required_setup_conditions()

    def choose_execution_mode(self, feat: FeatureSnapshot, side: str, *, allow_aggressive: bool = True) -> str:
        if feat.mid is None or feat.spread_ticks is None:
            return "NO_TRADE"

        expected_move_ticks = self._expected_move_ticks(feat, side)
        if self._spread_ratio_blocked(expected_move_ticks=expected_move_ticks, spread_ticks=feat.spread_ticks):
            return "NO_TRADE"
        maker_fee_ticks = bps_to_ticks(feat.mid, self.cfg.maker_fee_bps, self.cfg.tick_size)
        taker_fee_ticks = bps_to_ticks(feat.mid, self.cfg.taker_fee_bps, self.cfg.tick_size)

        if side == "BUY":
            fill_prob = feat.fill_prob_bid1_2s or 0.0
            passive_edge = edge_passive_long(
                p_fill=fill_prob,
                expected_move_ticks=expected_move_ticks,
                adverse_prob=self._adverse_prob(feat, side),
                adverse_cost_ticks=self.cfg.adverse_cost_ticks,
                maker_fee_ticks=maker_fee_ticks,
            )
            aggressive_edge = edge_aggressive_long(
                expected_move_ticks=expected_move_ticks,
                spread_cost_ticks=feat.spread_ticks,
                taker_fee_ticks=taker_fee_ticks,
                slippage_ticks=self.cfg.aggressive_slippage_ticks,
            )
            if (
                (not self.cfg.use_passive_fill_prob_hard_gate or fill_prob >= self.cfg.min_fill_prob_passive)
                and self._optional_or_inf(feat.fill_eta_bid1_ms) < self._optional_or_inf(feat.etd_ask_1_3_ms)
                and (feat.score_long or 0.0) >= self.cfg.passive_entry_score
                and passive_edge >= aggressive_edge
                and passive_edge > 0.0
            ):
                return "LONG_PASSIVE"
            if (
                allow_aggressive
                and self.cfg.allow_aggressive_entries
                and (feat.score_long or 0.0) >= self.cfg.aggressive_entry_score
                and aggressive_edge > 0.0
            ):
                return "LONG_AGGRESSIVE"
            return "NO_TRADE"

        fill_prob = feat.fill_prob_ask1_2s or 0.0
        passive_edge = edge_passive_short(
            p_fill=fill_prob,
            expected_move_ticks=expected_move_ticks,
            adverse_prob=self._adverse_prob(feat, side),
            adverse_cost_ticks=self.cfg.adverse_cost_ticks,
            maker_fee_ticks=maker_fee_ticks,
        )
        aggressive_edge = edge_aggressive_short(
            expected_move_ticks=expected_move_ticks,
            spread_cost_ticks=feat.spread_ticks,
            taker_fee_ticks=taker_fee_ticks,
            slippage_ticks=self.cfg.aggressive_slippage_ticks,
        )
        if (
            (not self.cfg.use_passive_fill_prob_hard_gate or fill_prob >= self.cfg.min_fill_prob_passive)
            and self._optional_or_inf(feat.fill_eta_ask1_ms) < self._optional_or_inf(feat.etd_bid_1_3_ms)
            and (feat.score_short or 0.0) >= self.cfg.passive_entry_score
            and passive_edge >= aggressive_edge
            and passive_edge > 0.0
        ):
            return "SHORT_PASSIVE"
        if (
            allow_aggressive
            and self.cfg.allow_aggressive_entries
            and (feat.score_short or 0.0) >= self.cfg.aggressive_entry_score
            and aggressive_edge > 0.0
        ):
            return "SHORT_AGGRESSIVE"
        return "NO_TRADE"

    def decide(self, feat: FeatureSnapshot) -> SignalDecision:
        score_long, long_reasons = self.score_long(feat)
        score_short, short_reasons = self.score_short(feat)
        feat.score_long = score_long
        feat.score_short = score_short

        if feat.regime in {"TOXIC", "ILLIQUID", "STALE"}:
            return SignalDecision("NO_TRADE", score_long, score_short, feat.regime or "UNKNOWN", ["REGIME_BLOCK"])

        balanced_passive_only = feat.regime == "BALANCED" and self.cfg.balanced_passive_only
        passive_score_floor = self.cfg.passive_entry_score + (
            self.cfg.balanced_passive_score_boost if balanced_passive_only else 0.0
        )

        if self.long_setup(feat) and score_long >= passive_score_floor and score_long >= score_short:
            action = self.choose_execution_mode(feat, "BUY", allow_aggressive=not balanced_passive_only)
            return SignalDecision(action, score_long, score_short, feat.regime or "UNKNOWN", long_reasons)

        if self.short_setup(feat) and score_short >= passive_score_floor and score_short > score_long:
            action = self.choose_execution_mode(feat, "SELL", allow_aggressive=not balanced_passive_only)
            return SignalDecision(action, score_long, score_short, feat.regime or "UNKNOWN", short_reasons)

        if feat.score_long is not None and feat.score_long <= self.cfg.urgent_exit_score:
            return SignalDecision("URGENT_EXIT_LONG", score_long, score_short, feat.regime or "UNKNOWN", ["SOFT_STOP"])
        if feat.score_short is not None and feat.score_short <= self.cfg.urgent_exit_score:
            return SignalDecision("URGENT_EXIT_SHORT", score_long, score_short, feat.regime or "UNKNOWN", ["SOFT_STOP"])

        return SignalDecision("NO_TRADE", score_long, score_short, feat.regime or "UNKNOWN", [])

    def _expected_move_ticks(self, feat: FeatureSnapshot, side: str) -> float:
        score = feat.score_long if side == "BUY" else feat.score_short
        return max(0.0, score or 0.0) * self.cfg.score_to_expected_move_ticks

    def _adverse_prob(self, feat: FeatureSnapshot, side: str) -> float:
        if side == "BUY":
            return min(
                1.0,
                max(
                    feat.spoof_bid or 0.0,
                    (feat.absorb_ask or 0.0) / max(self.cfg.absorption_threshold, 1e-12),
                ),
            )
        return min(
            1.0,
            max(
                feat.spoof_ask or 0.0,
                (feat.absorb_bid or 0.0) / max(self.cfg.absorption_threshold, 1e-12),
            ),
        )

    @staticmethod
    def _optional_or_inf(value: float | None) -> float:
        return float("inf") if value is None else value

    @staticmethod
    def _setup_condition_count(*conditions: bool) -> int:
        return sum(1 for condition in conditions if condition)

    def _required_setup_conditions(self) -> int:
        return max(1, min(4, self.cfg.setup_min_conditions))

    def _spread_ratio_blocked(self, *, expected_move_ticks: float, spread_ticks: float) -> bool:
        threshold = self.cfg.min_expected_move_over_spread
        if threshold <= 0.0 or spread_ticks <= 0.0:
            return False
        return (expected_move_ticks / spread_ticks) < threshold
