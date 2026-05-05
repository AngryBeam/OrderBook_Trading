"""Pure metric functions for book, flow, liquidity, and queue features."""

from __future__ import annotations

from math import exp


def compute_mid(best_bid: float, best_ask: float) -> float:
    return (best_bid + best_ask) / 2.0


def compute_spread(best_bid: float, best_ask: float) -> float:
    return best_ask - best_bid


def compute_spread_ticks(best_bid: float, best_ask: float, tick_size: float) -> float:
    return (best_ask - best_bid) / tick_size


def compute_microprice(
    best_bid: float,
    best_ask: float,
    bid_qty_1: float,
    ask_qty_1: float,
    eps: float = 1e-12,
) -> float:
    return (best_ask * bid_qty_1 + best_bid * ask_qty_1) / (bid_qty_1 + ask_qty_1 + eps)


def compute_microprice_skew_ticks(microprice: float, mid: float, tick_size: float) -> float:
    return (microprice - mid) / tick_size


def compute_weighted_depth(
    levels: list[tuple[float, float]],
    best_price: float,
    tick_size: float,
    lambda_: float,
) -> float:
    total = 0.0
    for price, qty in levels:
        distance_ticks = abs(price - best_price) / max(tick_size, 1e-12)
        weight = exp(-lambda_ * distance_ticks)
        total += weight * qty
    return total


def compute_book_imbalance(weighted_bid: float, weighted_ask: float, eps: float = 1e-12) -> float:
    return (weighted_bid - weighted_ask) / (weighted_bid + weighted_ask + eps)


def compute_ofi_event(
    prev_best_bid: float,
    prev_bid_qty: float,
    prev_best_ask: float,
    prev_ask_qty: float,
    best_bid: float,
    bid_qty: float,
    best_ask: float,
    ask_qty: float,
) -> float:
    e = 0.0
    e += bid_qty if best_bid >= prev_best_bid else 0.0
    e -= prev_bid_qty if best_bid <= prev_best_bid else 0.0
    e -= ask_qty if best_ask <= prev_best_ask else 0.0
    e += prev_ask_qty if best_ask >= prev_best_ask else 0.0
    return e


def aggregate_ofi(events: list[float]) -> float:
    return float(sum(events))


def compute_avi(buy_aggr_vol: float, sell_aggr_vol: float, eps: float = 1e-12) -> float:
    return (buy_aggr_vol - sell_aggr_vol) / (buy_aggr_vol + sell_aggr_vol + eps)


def update_cvd(prev_cvd: float, buy_aggr_vol: float, sell_aggr_vol: float) -> float:
    return prev_cvd + buy_aggr_vol - sell_aggr_vol


def attribute_level_delta(prev_qty: float, new_qty: float, traded_vol_at_price: float) -> dict[str, float]:
    if new_qty > prev_qty:
        return {"add": new_qty - prev_qty, "cancel": 0.0, "fill": 0.0}
    reduction = prev_qty - new_qty
    fill = min(reduction, traded_vol_at_price)
    cancel = max(0.0, reduction - fill)
    return {"add": 0.0, "cancel": cancel, "fill": fill}


def compute_fill_rate(fill_vol: float, exposure: float, eps: float = 1e-12) -> float:
    return fill_vol / (exposure + eps)


def compute_cancel_rate(cancel_vol: float, exposure: float, eps: float = 1e-12) -> float:
    return cancel_vol / (exposure + eps)


def compute_add_rate(add_vol: float, window_seconds: float) -> float:
    return add_vol / max(window_seconds, 1e-12)


def compute_hitshare(fill_vol: float, cancel_vol: float, eps: float = 1e-12) -> float:
    return fill_vol / (fill_vol + cancel_vol + eps)


def compute_refill_ratio(add_after_hit: float, fill_vol: float, eps: float = 1e-12) -> float:
    return add_after_hit / (fill_vol + eps)


def compute_net_depletion(fill_vol: float, cancel_vol: float, add_vol: float) -> float:
    return fill_vol + cancel_vol - add_vol


def compute_etd_ms(total_qty: float, depletion_rate_per_sec: float, eps: float = 1e-12) -> float:
    return 1_000.0 * total_qty / max(depletion_rate_per_sec, eps)


def compute_spoof_ratio(short_lived_canceled_vol: float, short_lived_added_vol: float, eps: float = 1e-12) -> float:
    return short_lived_canceled_vol / (short_lived_added_vol + eps)


def compute_absorption(aggressive_vol: float, favorable_price_move_ticks: float) -> float:
    return aggressive_vol / (1.0 + max(0.0, favorable_price_move_ticks))


def update_volume_profile(vp: dict[float, float], price: float, qty: float) -> None:
    vp[price] = vp.get(price, 0.0) + qty


def compute_poc(vp: dict[float, float]) -> float | None:
    if not vp:
        return None
    return max(vp.items(), key=lambda item: item[1])[0]


def find_nearest_hvn_lvn(vp: dict[float, float], reference_price: float) -> tuple[float | None, float | None, float | None, float | None]:
    if not vp:
        return None, None, None, None
    sorted_items = sorted(vp.items())
    total = len(sorted_items)
    if total == 0:
        return None, None, None, None
    descending = sorted(sorted_items, key=lambda item: item[1], reverse=True)
    hvn_candidates = [price for price, _ in descending[: max(1, total // 4)]]
    lvn_candidates = [price for price, _ in descending[-max(1, total // 4) :]]

    hvn_above = min((price for price in hvn_candidates if price >= reference_price), default=None, key=lambda value: abs(value - reference_price))
    hvn_below = min((price for price in hvn_candidates if price <= reference_price), default=None, key=lambda value: abs(value - reference_price))
    lvn_above = min((price for price in lvn_candidates if price >= reference_price), default=None, key=lambda value: abs(value - reference_price))
    lvn_below = min((price for price in lvn_candidates if price <= reference_price), default=None, key=lambda value: abs(value - reference_price))
    return hvn_above, hvn_below, lvn_above, lvn_below


def estimate_queue_ahead_fifo(visible_qty_at_level: float) -> float:
    return visible_qty_at_level


def update_queue_ahead_fifo(queue_ahead: float, trade_to_level: float, cancel_at_level: float, rho: float = 0.5) -> float:
    return max(0.0, queue_ahead - trade_to_level - rho * cancel_at_level)


def estimate_fill_eta_ms(queue_ahead: float, own_qty: float, fill_rate_per_sec: float, eps: float = 1e-12) -> float:
    return 1_000.0 * (queue_ahead + own_qty) / max(fill_rate_per_sec, eps)


def estimate_fill_probability(horizon_ms: float, eta_ms: float) -> float:
    if eta_ms <= 0:
        return 1.0
    return 1.0 - exp(-horizon_ms / eta_ms)


def bps_to_ticks(mid_price: float, fee_bps: float, tick_size: float) -> float:
    return (fee_bps / 10_000.0) * mid_price / max(tick_size, 1e-12)


def edge_passive_long(
    p_fill: float,
    expected_move_ticks: float,
    adverse_prob: float,
    adverse_cost_ticks: float,
    maker_fee_ticks: float,
) -> float:
    return p_fill * expected_move_ticks - adverse_prob * adverse_cost_ticks - maker_fee_ticks


def edge_aggressive_long(
    expected_move_ticks: float,
    spread_cost_ticks: float,
    taker_fee_ticks: float,
    slippage_ticks: float,
) -> float:
    return expected_move_ticks - spread_cost_ticks - taker_fee_ticks - slippage_ticks


def edge_passive_short(
    p_fill: float,
    expected_move_ticks: float,
    adverse_prob: float,
    adverse_cost_ticks: float,
    maker_fee_ticks: float,
) -> float:
    return p_fill * expected_move_ticks - adverse_prob * adverse_cost_ticks - maker_fee_ticks


def edge_aggressive_short(
    expected_move_ticks: float,
    spread_cost_ticks: float,
    taker_fee_ticks: float,
    slippage_ticks: float,
) -> float:
    return expected_move_ticks - spread_cost_ticks - taker_fee_ticks - slippage_ticks


def robust_zscore(x: float, median: float, mad: float, eps: float = 1e-12) -> float:
    return (x - median) / (1.4826 * mad + eps)
