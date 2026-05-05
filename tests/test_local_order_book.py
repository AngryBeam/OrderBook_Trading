from orderbook_trading.core.local_order_book import LocalOrderBook
from orderbook_trading.core.types import BookDelta


def test_snapshot_and_delta_apply_cleanly() -> None:
    book = LocalOrderBook(depth_cap=5)
    book.load_snapshot(
        bids=[(100.0, 1.0), (99.0, 2.0)],
        asks=[(101.0, 1.5), (102.0, 3.0)],
        seq=10,
    )

    delta = BookDelta(
        symbol="BTC",
        bids=[(100.0, 1.25), (98.0, 4.0)],
        asks=[(101.0, 0.0), (100.5, 1.0)],
        seq_start=11,
        seq_end=11,
        checksum=None,
        exchange_ts=11,
        recv_ts=11,
        mono_ts=11,
    )
    applied = book.apply_delta(delta)

    assert applied is True
    assert book.best_bid() == 100.0
    assert book.best_ask() == 100.5
    assert book.get_qty("BUY", 98.0) == 4.0
    assert book.get_qty("SELL", 101.0) == 0.0
    assert book.is_stale is False


def test_sequence_gap_marks_book_stale() -> None:
    book = LocalOrderBook(depth_cap=5)
    book.load_snapshot(
        bids=[(100.0, 1.0)],
        asks=[(101.0, 1.0)],
        seq=10,
    )

    delta = BookDelta(
        symbol="BTC",
        bids=[(100.0, 2.0)],
        asks=[],
        seq_start=13,
        seq_end=13,
        checksum=None,
        exchange_ts=13,
        recv_ts=13,
        mono_ts=13,
    )

    applied = book.apply_delta(delta)

    assert applied is False
    assert book.is_stale is True

