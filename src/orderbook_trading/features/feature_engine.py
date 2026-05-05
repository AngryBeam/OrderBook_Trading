"""Feature snapshot construction from live market state and rolling aggregates."""

from __future__ import annotations

from dataclasses import dataclass

from orderbook_trading.core.local_order_book import LocalOrderBook
from orderbook_trading.core.rolling_store import RollingWindowStore
from orderbook_trading.core.trade_tape import TradeTape
from orderbook_trading.features.metrics import (
    compute_absorption,
    compute_add_rate,
    compute_avi,
    compute_book_imbalance,
    compute_cancel_rate,
    compute_etd_ms,
    compute_fill_rate,
    compute_hitshare,
    compute_microprice,
    compute_microprice_skew_ticks,
    compute_mid,
    compute_net_depletion,
    compute_poc,
    compute_refill_ratio,
    compute_spoof_ratio,
    compute_spread,
    compute_spread_ticks,
    compute_weighted_depth,
    find_nearest_hvn_lvn,
)
from orderbook_trading.settings import StrategyConfig


@dataclass
class FeatureSnapshot:
    symbol: str
    ts: int

    best_bid: float | None = None
    best_ask: float | None = None
    bid_qty_1: float | None = None
    ask_qty_1: float | None = None
    mid: float | None = None
    spread: float | None = None
    spread_ticks: float | None = None
    recent_median_spread_ticks: float | None = None
    microprice: float | None = None
    microprice_skew_ticks: float | None = None

    imbalance_3: float | None = None
    imbalance_5: float | None = None
    imbalance_10: float | None = None
    imbalance_25: float | None = None

    ofi_100ms: float | None = None
    ofi_500ms: float | None = None
    ofi_2s: float | None = None

    avi_100ms: float | None = None
    avi_500ms: float | None = None
    avi_2s: float | None = None
    cvd: float | None = None
    buy_aggr_vol_500ms: float | None = None
    sell_aggr_vol_500ms: float | None = None

    fill_rate_bid_1: float | None = None
    fill_rate_ask_1: float | None = None
    cancel_rate_bid_1: float | None = None
    cancel_rate_ask_1: float | None = None
    add_rate_bid_1: float | None = None
    add_rate_ask_1: float | None = None

    hitshare_bid_1: float | None = None
    hitshare_ask_1: float | None = None
    refill_bid_1: float | None = None
    refill_ask_1: float | None = None

    etd_bid_1_3_ms: float | None = None
    etd_ask_1_3_ms: float | None = None

    spoof_bid: float | None = None
    spoof_ask: float | None = None
    absorb_bid: float | None = None
    absorb_ask: float | None = None
    book_speed_100ms: float | None = None
    best_change_rate_500ms: float | None = None

    poc_price: float | None = None
    nearest_hvn_above: float | None = None
    nearest_hvn_below: float | None = None
    nearest_lvn_above: float | None = None
    nearest_lvn_below: float | None = None

    queue_ahead_bid1: float | None = None
    fill_eta_bid1_ms: float | None = None
    fill_prob_bid1_2s: float | None = None
    queue_ahead_ask1: float | None = None
    fill_eta_ask1_ms: float | None = None
    fill_prob_ask1_2s: float | None = None

    score_long: float | None = None
    score_short: float | None = None
    regime: str | None = None

    stale: bool = False
    latency_ms: float | None = None
    quote_life_ms: float | None = None


class FeatureEngine:
    """Compute feature snapshots from current book plus rolling windows."""

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg

    def compute(
        self,
        book: LocalOrderBook,
        tape: TradeTape,
        rolling: RollingWindowStore,
        now_ts: int,
        *,
        freshness_now_ts: int | None = None,
    ) -> FeatureSnapshot:
        snapshot = FeatureSnapshot(symbol=self.cfg.symbol, ts=now_ts, stale=book.is_stale)

        best_bid = book.best_bid()
        best_ask = book.best_ask()
        if best_bid is None or best_ask is None:
            snapshot.stale = True
            return snapshot

        bid_qty_1 = book.get_qty("BUY", best_bid)
        ask_qty_1 = book.get_qty("SELL", best_ask)
        snapshot.best_bid = best_bid
        snapshot.best_ask = best_ask
        snapshot.bid_qty_1 = bid_qty_1
        snapshot.ask_qty_1 = ask_qty_1
        snapshot.mid = compute_mid(best_bid, best_ask)
        snapshot.spread = compute_spread(best_bid, best_ask)
        snapshot.spread_ticks = compute_spread_ticks(best_bid, best_ask, self.cfg.tick_size)
        snapshot.microprice = compute_microprice(best_bid, best_ask, bid_qty_1, ask_qty_1)
        snapshot.microprice_skew_ticks = compute_microprice_skew_ticks(snapshot.microprice, snapshot.mid, self.cfg.tick_size)

        for levels, field_name in ((3, "imbalance_3"), (5, "imbalance_5"), (10, "imbalance_10"), (25, "imbalance_25")):
            bids = [(level.price, level.qty) for level in book.top_n_bids(levels)]
            asks = [(level.price, level.qty) for level in book.top_n_asks(levels)]
            weighted_bid = compute_weighted_depth(bids, best_bid, self.cfg.tick_size, self.cfg.imbalance_lambda)
            weighted_ask = compute_weighted_depth(asks, best_ask, self.cfg.tick_size, self.cfg.imbalance_lambda)
            setattr(snapshot, field_name, compute_book_imbalance(weighted_bid, weighted_ask))

        w100 = rolling.get(100, now_ts=now_ts)
        w500 = rolling.get(500, now_ts=now_ts)
        w2000 = rolling.get(2_000, now_ts=now_ts)
        w5m = rolling.get(300_000, now_ts=now_ts)
        w30m = rolling.get(1_800_000, now_ts=now_ts)

        snapshot.ofi_100ms = self._safe_float(w100.get("ofi"), 0.0)
        snapshot.ofi_500ms = self._safe_float(w500.get("ofi"), 0.0)
        snapshot.ofi_2s = self._safe_float(w2000.get("ofi"), 0.0)

        snapshot.avi_100ms = compute_avi(self._safe_float(w100.get("buy_aggr_vol"), 0.0), self._safe_float(w100.get("sell_aggr_vol"), 0.0))
        snapshot.avi_500ms = compute_avi(self._safe_float(w500.get("buy_aggr_vol"), 0.0), self._safe_float(w500.get("sell_aggr_vol"), 0.0))
        snapshot.avi_2s = compute_avi(self._safe_float(w2000.get("buy_aggr_vol"), 0.0), self._safe_float(w2000.get("sell_aggr_vol"), 0.0))
        snapshot.cvd = self._safe_float(w30m.get("cvd"), 0.0)
        snapshot.buy_aggr_vol_500ms = self._safe_float(w500.get("buy_aggr_vol"), 0.0)
        snapshot.sell_aggr_vol_500ms = self._safe_float(w500.get("sell_aggr_vol"), 0.0)

        window_500_sec = 0.5
        fill_bid = self._safe_float(w500.get("fill_vol_bid_1"), 0.0)
        fill_ask = self._safe_float(w500.get("fill_vol_ask_1"), 0.0)
        cancel_bid = self._safe_float(w500.get("cancel_vol_bid_1"), 0.0)
        cancel_ask = self._safe_float(w500.get("cancel_vol_ask_1"), 0.0)
        add_bid = self._safe_float(w500.get("add_vol_bid_1"), 0.0)
        add_ask = self._safe_float(w500.get("add_vol_ask_1"), 0.0)
        exposure_bid = self._safe_float(w500.get("exposure_bid_1"), 0.0)
        exposure_ask = self._safe_float(w500.get("exposure_ask_1"), 0.0)

        snapshot.fill_rate_bid_1 = compute_fill_rate(fill_bid, exposure_bid)
        snapshot.fill_rate_ask_1 = compute_fill_rate(fill_ask, exposure_ask)
        snapshot.cancel_rate_bid_1 = compute_cancel_rate(cancel_bid, exposure_bid)
        snapshot.cancel_rate_ask_1 = compute_cancel_rate(cancel_ask, exposure_ask)
        snapshot.add_rate_bid_1 = compute_add_rate(add_bid, window_500_sec)
        snapshot.add_rate_ask_1 = compute_add_rate(add_ask, window_500_sec)

        snapshot.hitshare_bid_1 = compute_hitshare(fill_bid, cancel_bid)
        snapshot.hitshare_ask_1 = compute_hitshare(fill_ask, cancel_ask)
        snapshot.refill_bid_1 = compute_refill_ratio(add_bid, fill_bid)
        snapshot.refill_ask_1 = compute_refill_ratio(add_ask, fill_ask)

        nd_bid = compute_net_depletion(fill_bid, cancel_bid, add_bid)
        nd_ask = compute_net_depletion(fill_ask, cancel_ask, add_ask)
        snapshot.etd_bid_1_3_ms = compute_etd_ms(self._safe_float(w500.get("last_bid_qty_1"), bid_qty_1), nd_bid / window_500_sec if window_500_sec > 0 else 0.0)
        snapshot.etd_ask_1_3_ms = compute_etd_ms(self._safe_float(w500.get("last_ask_qty_1"), ask_qty_1), nd_ask / window_500_sec if window_500_sec > 0 else 0.0)

        snapshot.spoof_bid = compute_spoof_ratio(
            self._safe_float(w500.get("short_lived_cancel_vol_bid_1"), cancel_bid),
            self._safe_float(w500.get("short_lived_add_vol_bid_1"), add_bid),
        )
        snapshot.spoof_ask = compute_spoof_ratio(
            self._safe_float(w500.get("short_lived_cancel_vol_ask_1"), cancel_ask),
            self._safe_float(w500.get("short_lived_add_vol_ask_1"), add_ask),
        )

        favorable_up_ticks = max(0.0, (best_bid - self._safe_float(w500.get("first_best_bid"), best_bid)) / max(self.cfg.tick_size, 1e-12))
        favorable_down_ticks = max(0.0, (self._safe_float(w500.get("first_best_ask"), best_ask) - best_ask) / max(self.cfg.tick_size, 1e-12))
        snapshot.absorb_ask = compute_absorption(snapshot.buy_aggr_vol_500ms or 0.0, favorable_up_ticks)
        snapshot.absorb_bid = compute_absorption(snapshot.sell_aggr_vol_500ms or 0.0, favorable_down_ticks)

        snapshot.book_speed_100ms = self._safe_float(w100.get("book_speed"), 0.0)
        snapshot.best_change_rate_500ms = self._safe_float(w500.get("best_change_count"), 0.0) / window_500_sec

        vp = dict(w30m.get("vp", {}) or w5m.get("vp", {}))
        snapshot.poc_price = compute_poc(vp)
        (
            snapshot.nearest_hvn_above,
            snapshot.nearest_hvn_below,
            snapshot.nearest_lvn_above,
            snapshot.nearest_lvn_below,
        ) = find_nearest_hvn_lvn(vp, snapshot.mid)

        freshness_ts = now_ts if freshness_now_ts is None else freshness_now_ts
        if book.last_recv_ts is not None:
            snapshot.latency_ms = max(0.0, float(freshness_ts - book.last_recv_ts))
        quote_life_samples = self._safe_float(w500.get("quote_life_samples"), 0.0)
        if quote_life_samples > 0:
            snapshot.quote_life_ms = self._safe_float(w500.get("quote_life_ms_sum"), 0.0) / quote_life_samples

        return snapshot

    @staticmethod
    def _safe_float(value: float | int | None, default: float) -> float:
        if value is None:
            return default
        return float(value)
