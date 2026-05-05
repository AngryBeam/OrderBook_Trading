from orderbook_trading.core.types import BookSnapshot, TradePrint
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.strategy_engine import StrategyEngine


def test_strategy_engine_generates_evaluation() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0)
    engine = StrategyEngine(cfg)

    snapshot = BookSnapshot(
        symbol="BTC",
        bids=[(100.0, 10.0), (99.0, 5.0)],
        asks=[(101.0, 8.0), (102.0, 4.0)],
        seq=1,
        exchange_ts=1_000,
        recv_ts=1_000,
        mono_ts=1_000,
    )
    evaluation = engine.on_book_snapshot(snapshot)
    assert evaluation.feature_snapshot.best_bid == 100.0
    assert evaluation.feature_snapshot.best_ask == 101.0

    trade = TradePrint(
        symbol="BTC",
        price=101.0,
        qty=1.0,
        side="BUY",
        exchange_ts=1_100,
        recv_ts=1_100,
        mono_ts=1_100,
    )
    evaluation = engine.on_trade(trade)
    assert evaluation.feature_snapshot.buy_aggr_vol_500ms == 1.0
    assert evaluation.decision.regime in {
        "BALANCED",
        "BUY_CONTINUATION",
        "SELL_CONTINUATION",
        "BUY_ABSORPTION",
        "SELL_ABSORPTION",
        "STALE",
        "TOXIC",
        "ILLIQUID",
    }


def test_strategy_engine_can_use_recv_time_for_freshness() -> None:
    stale_cfg = StrategyConfig(symbol="BTC", tick_size=1.0, stale_after_ms=2_000.0, use_recv_time_for_freshness=False)
    recv_cfg = StrategyConfig(symbol="BTC", tick_size=1.0, stale_after_ms=2_000.0, use_recv_time_for_freshness=True)
    stale_engine = StrategyEngine(stale_cfg)
    recv_engine = StrategyEngine(recv_cfg)

    snapshot = BookSnapshot(
        symbol="BTC",
        bids=[(100.0, 10.0)],
        asks=[(101.0, 10.0)],
        seq=1,
        exchange_ts=1_000,
        recv_ts=3_000,
        mono_ts=3_000,
    )
    stale_engine.on_book_snapshot(snapshot)
    recv_engine.on_book_snapshot(snapshot)

    trade = TradePrint(
        symbol="BTC",
        price=101.0,
        qty=1.0,
        side="BUY",
        exchange_ts=6_000,
        recv_ts=3_200,
        mono_ts=3_200,
    )

    stale_eval = stale_engine.on_trade(trade)
    recv_eval = recv_engine.on_trade(trade)

    assert stale_eval.feature_snapshot.stale is True
    assert stale_eval.feature_snapshot.latency_ms == 3_000.0
    assert recv_eval.feature_snapshot.stale is False
    assert recv_eval.feature_snapshot.latency_ms == 200.0
