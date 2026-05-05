import json

from orderbook_trading.apps.paper_monitoring import PaperSymbolRuntimeStats
from orderbook_trading.apps.paper_runtime import PaperTrader
from orderbook_trading.execution.execution_manager import ExecutionManager
from orderbook_trading.execution.paper import PaperExecutionClient
from orderbook_trading.features.feature_engine import FeatureSnapshot
from orderbook_trading.replay.recorder import Recorder
from orderbook_trading.risk.risk_manager import RiskManager
from orderbook_trading.settings import StrategyConfig
from orderbook_trading.strategy.signal_engine import SignalDecision
from orderbook_trading.strategy.strategy_engine import StrategyEvaluation


class DummyEngine:
    def __init__(self, evaluation: StrategyEvaluation):
        self.last_evaluation = evaluation


def _evaluation(
    ts: int,
    *,
    best_bid: float,
    best_ask: float,
    action: str = "NO_TRADE",
    score_long: float = 0.0,
    score_short: float = 0.0,
    regime: str = "BALANCED",
    stale: bool = False,
) -> StrategyEvaluation:
    return StrategyEvaluation(
        feature_snapshot=FeatureSnapshot(
            symbol="TEST",
            ts=ts,
            best_bid=best_bid,
            best_ask=best_ask,
            mid=(best_bid + best_ask) / 2.0,
            spread_ticks=best_ask - best_bid,
            regime=regime,
            stale=stale,
        ),
        decision=SignalDecision(
            action=action,
            score_long=score_long,
            score_short=score_short,
            regime=regime,
            reason_codes=[],
        ),
    )


def test_paper_trader_force_flatten_records_fill_and_trade_summary(tmp_path) -> None:
    cfg = StrategyConfig(symbol="TEST", tick_size=1.0, maker_fee_bps=0.0, taker_fee_bps=0.0)
    adapter = PaperExecutionClient()
    execution = ExecutionManager(adapter, symbol="TEST")
    stats = PaperSymbolRuntimeStats(symbol="TEST")
    engine = DummyEngine(_evaluation(1_000, best_bid=99.0, best_ask=101.0))
    recorder = Recorder(tmp_path)
    trader = PaperTrader(
        symbol="TEST",
        cfg=cfg,
        engine=engine,
        risk=RiskManager(cfg),
        execution=execution,
        adapter=adapter,
        recorder=recorder,
        stats=stats,
        print_every_ms=30_000,
    )

    entry_id = execution.place_entry(side="BUY", price=100.0, qty=0.002, post_only=True, tag="LONG_PASSIVE")
    trader._apply_paper_fill(execution.working_orders[entry_id], fill_price=100.0, fill_ts=1_000)
    engine.last_evaluation = _evaluation(2_000, best_bid=101.0, best_ask=102.0)

    flatten_fill = trader.force_flatten(reason="unit_test")
    recorder.close()

    assert flatten_fill is not None
    assert flatten_fill["event_type"] == "paper_forced_flatten"
    assert flatten_fill["forced_flatten"] is True
    assert execution.position.qty == 0.0
    assert stats.forced_flatten_fills == 1
    assert stats.completed_trades == 1
    assert stats.net_pnl == 0.002

    trade_summary = json.loads((tmp_path / "trades.ndjson").read_text(encoding="utf-8").strip())
    assert trade_summary["direction"] == "LONG"
    assert trade_summary["forced_flatten"] is True
    assert trade_summary["gross_pnl"] == 0.002
    assert trade_summary["net_pnl"] == 0.002


def test_paper_trader_records_entry_cancel_reason(tmp_path) -> None:
    cfg = StrategyConfig(symbol="TEST", tick_size=1.0, max_order_age_ms=60_000)
    adapter = PaperExecutionClient()
    execution = ExecutionManager(adapter, symbol="TEST")
    stats = PaperSymbolRuntimeStats(symbol="TEST")
    engine = DummyEngine(_evaluation(1_000, best_bid=99.0, best_ask=101.0))
    recorder = Recorder(tmp_path)
    trader = PaperTrader(
        symbol="TEST",
        cfg=cfg,
        engine=engine,
        risk=RiskManager(cfg),
        execution=execution,
        adapter=adapter,
        recorder=recorder,
        stats=stats,
        print_every_ms=30_000,
    )

    entry_id = execution.place_entry(side="BUY", price=99.0, qty=0.002, post_only=True, tag="LONG_PASSIVE")
    trader._record_order("entry_submitted", execution.working_orders[entry_id])

    trader._drive_orders()
    recorder.close()

    rows = [json.loads(line) for line in (tmp_path / "orders.ndjson").read_text(encoding="utf-8").splitlines()]
    cancel = next(row for row in rows if row["event_type"] == "entry_canceled")
    assert cancel["cancel_reason"] == "decision_no_trade"
    assert stats.canceled_orders == 1


def test_paper_trader_sticky_passive_entry_ignores_no_trade_but_not_toxic() -> None:
    cfg = StrategyConfig(
        symbol="TEST",
        tick_size=1.0,
        hold_passive_entries_until_toxic=True,
        max_order_age_ms=60_000,
    )
    adapter = PaperExecutionClient()
    execution = ExecutionManager(adapter, symbol="TEST")
    stats = PaperSymbolRuntimeStats(symbol="TEST")
    engine = DummyEngine(_evaluation(1_000, best_bid=99.0, best_ask=101.0, regime="ILLIQUID"))
    trader = PaperTrader(
        symbol="TEST",
        cfg=cfg,
        engine=engine,
        risk=RiskManager(cfg),
        execution=execution,
        adapter=adapter,
        recorder=None,
        stats=stats,
        print_every_ms=30_000,
    )
    entry_id = execution.place_entry(side="BUY", price=99.0, qty=0.002, post_only=True, tag="LONG_PASSIVE")
    order = execution.working_orders[entry_id]

    assert trader._entry_invalid_reason(order) is None

    engine.last_evaluation = _evaluation(2_000, best_bid=99.0, best_ask=101.0, regime="TOXIC")
    assert trader._entry_invalid_reason(order) == "regime_toxic"


def test_paper_trader_lifecycle_guard_places_marketable_exit_on_max_holding_time() -> None:
    cfg = StrategyConfig(
        symbol="TEST",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        max_position_holding_ms=500,
    )
    adapter = PaperExecutionClient()
    execution = ExecutionManager(adapter, symbol="TEST")
    stats = PaperSymbolRuntimeStats(symbol="TEST")
    engine = DummyEngine(_evaluation(1_000, best_bid=99.0, best_ask=101.0, action="LONG_PASSIVE", score_long=2.0))
    trader = PaperTrader(
        symbol="TEST",
        cfg=cfg,
        engine=engine,
        risk=RiskManager(cfg),
        execution=execution,
        adapter=adapter,
        recorder=None,
        stats=stats,
        print_every_ms=30_000,
    )

    entry_id = execution.place_entry(side="BUY", price=100.0, qty=0.002, post_only=True, tag="LONG_PASSIVE")
    trader._apply_paper_fill(execution.working_orders[entry_id], fill_price=100.0, fill_ts=1_000)
    engine.last_evaluation = _evaluation(1_600, best_bid=99.0, best_ask=101.0)

    trader._drive_orders()

    exit_order = execution.get_working_exit()
    assert exit_order is not None
    assert exit_order.is_post_only is False
    assert exit_order.tag == "EXIT:max_holding_time"


def test_paper_trader_lifecycle_guard_places_marketable_exit_on_adverse_ticks() -> None:
    cfg = StrategyConfig(
        symbol="TEST",
        tick_size=1.0,
        maker_fee_bps=0.0,
        taker_fee_bps=0.0,
        exit_adverse_ticks=2.0,
    )
    adapter = PaperExecutionClient()
    execution = ExecutionManager(adapter, symbol="TEST")
    stats = PaperSymbolRuntimeStats(symbol="TEST")
    engine = DummyEngine(_evaluation(1_000, best_bid=99.0, best_ask=101.0, action="LONG_PASSIVE", score_long=2.0))
    trader = PaperTrader(
        symbol="TEST",
        cfg=cfg,
        engine=engine,
        risk=RiskManager(cfg),
        execution=execution,
        adapter=adapter,
        recorder=None,
        stats=stats,
        print_every_ms=30_000,
    )

    entry_id = execution.place_entry(side="BUY", price=100.0, qty=0.002, post_only=True, tag="LONG_PASSIVE")
    trader._apply_paper_fill(execution.working_orders[entry_id], fill_price=100.0, fill_ts=1_000)
    engine.last_evaluation = _evaluation(1_100, best_bid=97.0, best_ask=99.0)

    trader._drive_orders()

    exit_order = execution.get_working_exit()
    assert exit_order is not None
    assert exit_order.is_post_only is False
    assert exit_order.tag == "EXIT:adverse_ticks"
