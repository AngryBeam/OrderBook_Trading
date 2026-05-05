from orderbook_trading.features.metrics import (
    attribute_level_delta,
    bps_to_ticks,
    compute_avi,
    compute_microprice,
    compute_ofi_event,
    compute_spread_ticks,
    edge_aggressive_long,
    edge_passive_long,
    estimate_fill_probability,
)


def test_compute_microprice() -> None:
    value = compute_microprice(100.0, 101.0, 10.0, 5.0)
    assert round(value, 6) == round((101.0 * 10.0 + 100.0 * 5.0) / 15.0, 6)


def test_compute_spread_ticks() -> None:
    assert compute_spread_ticks(100.0, 101.0, 0.5) == 2.0


def test_compute_ofi_event() -> None:
    value = compute_ofi_event(
        prev_best_bid=100.0,
        prev_bid_qty=4.0,
        prev_best_ask=101.0,
        prev_ask_qty=6.0,
        best_bid=100.0,
        bid_qty=6.0,
        best_ask=101.0,
        ask_qty=5.0,
    )
    assert value == 3.0


def test_attribute_level_delta() -> None:
    result = attribute_level_delta(prev_qty=10.0, new_qty=7.0, traded_vol_at_price=2.0)
    assert result == {"add": 0.0, "cancel": 1.0, "fill": 2.0}


def test_compute_avi() -> None:
    assert compute_avi(15.0, 5.0) > 0
    assert compute_avi(5.0, 15.0) < 0


def test_estimate_fill_probability_monotonic() -> None:
    near = estimate_fill_probability(500.0, 1_000.0)
    far = estimate_fill_probability(2_000.0, 1_000.0)
    assert far > near > 0


def test_edge_functions() -> None:
    fee_ticks = bps_to_ticks(100.0, 10.0, 1.0)
    assert fee_ticks == 0.1
    assert edge_passive_long(0.8, 4.0, 0.1, 1.0, fee_ticks) > 0
    assert edge_aggressive_long(2.0, 1.0, fee_ticks, 0.5) == 0.4

