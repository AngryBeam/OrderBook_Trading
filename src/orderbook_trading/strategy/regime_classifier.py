"""Rule-based market regime classification."""

from __future__ import annotations

from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.settings import StrategyConfig


class RegimeClassifier:
    """Classify market state from the current feature snapshot."""

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg

    def classify(self, feat: FeatureSnapshot) -> str:
        if feat.stale:
            return "STALE"
        if feat.spread_ticks is None:
            return "STALE"
        if (
            self.cfg.max_spread_over_recent_median > 0.0
            and feat.recent_median_spread_ticks is not None
            and feat.recent_median_spread_ticks > 0.0
        ):
            if feat.spread_ticks > feat.recent_median_spread_ticks * self.cfg.max_spread_over_recent_median:
                return "ILLIQUID"
        elif feat.spread_ticks > self.cfg.max_spread_ticks:
            return "ILLIQUID"
        if (feat.spoof_bid or 0.0) > self.cfg.spoof_toxic_threshold or (feat.spoof_ask or 0.0) > self.cfg.spoof_toxic_threshold:
            return "TOXIC"
        if (feat.book_speed_100ms or 0.0) <= 0 and (feat.buy_aggr_vol_500ms or 0.0) + (feat.sell_aggr_vol_500ms or 0.0) <= 0:
            return "ILLIQUID"

        long_continuation = (
            (feat.imbalance_5 or 0.0) > self.cfg.imbalance_trigger
            and (feat.microprice_skew_ticks or 0.0) > self.cfg.microprice_skew_trigger_ticks
            and (feat.ofi_500ms or 0.0) > 0.0
            and (feat.avi_500ms or 0.0) > self.cfg.avi_trigger
            and (feat.etd_ask_1_3_ms or float("inf")) < (feat.etd_bid_1_3_ms or float("inf"))
        )
        if long_continuation:
            return "BUY_CONTINUATION"

        short_continuation = (
            (feat.imbalance_5 or 0.0) < -self.cfg.imbalance_trigger
            and (feat.microprice_skew_ticks or 0.0) < -self.cfg.microprice_skew_trigger_ticks
            and (feat.ofi_500ms or 0.0) < 0.0
            and (feat.avi_500ms or 0.0) < -self.cfg.avi_trigger
            and (feat.etd_bid_1_3_ms or float("inf")) < (feat.etd_ask_1_3_ms or float("inf"))
        )
        if short_continuation:
            return "SELL_CONTINUATION"

        buy_absorption = (
            (feat.avi_500ms or 0.0) > self.cfg.avi_trigger
            and (feat.absorb_ask or 0.0) > self.cfg.absorption_threshold
            and (feat.microprice_skew_ticks or 0.0) <= self.cfg.microprice_skew_trigger_ticks
        )
        if buy_absorption:
            return "BUY_ABSORPTION"

        sell_absorption = (
            (feat.avi_500ms or 0.0) < -self.cfg.avi_trigger
            and (feat.absorb_bid or 0.0) > self.cfg.absorption_threshold
            and (feat.microprice_skew_ticks or 0.0) >= -self.cfg.microprice_skew_trigger_ticks
        )
        if sell_absorption:
            return "SELL_ABSORPTION"

        return "BALANCED"
