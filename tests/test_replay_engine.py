from pathlib import Path

from orderbook_trading.core.types import BookSnapshot, TradePrint
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.replay.replay_engine import ReplayConfig, ReplayEngine
from orderbook_trading.settings import StrategyConfig


def test_replay_engine_is_deterministic(tmp_path: Path) -> None:
    with Recorder(tmp_path) as recorder:
        recorder.log_market_event(
            "book_snapshot",
            BookSnapshot(
                symbol="BTC",
                bids=[(100.0, 10.0), (99.0, 5.0)],
                asks=[(101.0, 8.0), (102.0, 4.0)],
                seq=1,
                exchange_ts=1_000,
                recv_ts=1_000,
                mono_ts=1_000,
            ),
        )
        recorder.log_market_event(
            "trade",
            TradePrint(
                symbol="BTC",
                price=101.0,
                qty=2.0,
                side="BUY",
                exchange_ts=1_100,
                recv_ts=1_100,
                mono_ts=1_100,
            ),
        )
        recorder.log_market_event(
            "book_snapshot",
            BookSnapshot(
                symbol="BTC",
                bids=[(101.0, 12.0), (100.0, 5.0)],
                asks=[(102.0, 7.0), (103.0, 4.0)],
                seq=2,
                exchange_ts=1_600,
                recv_ts=1_600,
                mono_ts=1_600,
            ),
        )

    cfg = StrategyConfig(symbol="BTC", tick_size=1.0)
    engine = ReplayEngine(cfg)
    first = engine.run(tmp_path)
    second = engine.run(tmp_path)

    assert first.evaluations == second.evaluations
    assert first.summary == second.summary
    assert first.decisions == second.decisions
    assert first.traces == second.traces
    assert len(first.traces) == 2


def test_replay_engine_applies_passive_fill_delay() -> None:
    cfg = StrategyConfig(symbol="BTC", tick_size=1.0)
    replay_cfg = ReplayConfig(passive_fill_horizon_ms=2_000, passive_fill_probability_weight=True, markout_horizons_ms=(500, 1_000))
    engine = ReplayEngine(cfg, replay_cfg)

    decision = engine._compute_markout(  # noqa: SLF001 - direct unit coverage for deterministic math
        mids=[(1_000, 100.0), (1_500, 101.0), (2_000, 103.0)],
        ts=1_000,
        action="LONG_PASSIVE",
        reference_mid=100.0,
        score_long=1.5,
        score_short=0.0,
        spread_ticks=1.0,
        fill_eta_ms=500.0,
        fill_probability=0.5,
    )

    assert decision.entry_ts == 1_500
    assert decision.entry_mid == 101.0
    assert decision.markouts_ticks[500] == 0.0
    assert decision.markouts_ticks[1_000] == 2.0
    assert decision.expected_net_markouts_ticks[1_000] == 1.0
