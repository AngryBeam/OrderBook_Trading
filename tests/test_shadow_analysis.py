from orderbook_trading.analysis.shadow_analysis import combine_replay_results
from orderbook_trading.replay.replay_engine import ReplayDecisionMarkout, ReplayResult, ReplayTrace


def _decision(ts: int, action: str, raw_1000: float, expected_net_1000: float) -> ReplayDecisionMarkout:
    return ReplayDecisionMarkout(
        ts=ts,
        entry_ts=ts,
        action=action,
        reference_mid=100.0,
        entry_mid=100.0,
        score_long=1.0,
        score_short=0.0,
        fill_eta_ms=0.0,
        fill_probability=1.0,
        markouts_ticks={100: 0.0, 500: 0.0, 1_000: raw_1000, 2_000: raw_1000},
        net_markouts_ticks={100: 0.0, 500: 0.0, 1_000: raw_1000, 2_000: raw_1000},
        expected_markouts_ticks={100: 0.0, 500: 0.0, 1_000: raw_1000, 2_000: raw_1000},
        expected_net_markouts_ticks={100: 0.0, 500: 0.0, 1_000: expected_net_1000, 2_000: expected_net_1000},
    )


def _trace(ts: int, action: str, regime: str, score_long: float) -> ReplayTrace:
    return ReplayTrace(
        ts=ts,
        reference_mid=100.0,
        regime=regime,
        action=action,
        score_long=score_long,
        score_short=0.0,
        spread_ticks=1.0,
        fill_eta_bid1_ms=0.0,
        fill_eta_ask1_ms=None,
        fill_prob_bid1_2s=1.0,
        fill_prob_ask1_2s=None,
    )


def test_combine_replay_results_merges_counts_and_recomputes_summary() -> None:
    left = ReplayResult(
        evaluations=2,
        traces=[_trace(1_000, "NO_TRADE", "BALANCED", 0.8), _trace(2_000, "LONG_PASSIVE", "BUY_CONTINUATION", 1.3)],
        decisions=[_decision(2_000, "LONG_PASSIVE", 2.0, 1.0)],
        summary={},
    )
    right = ReplayResult(
        evaluations=3,
        traces=[_trace(3_000, "LONG_PASSIVE", "BUY_CONTINUATION", 1.5)],
        decisions=[_decision(3_000, "LONG_PASSIVE", 4.0, 3.0)],
        summary={},
    )

    combined = combine_replay_results([left, right])

    assert combined.evaluations == 5
    assert len(combined.traces) == 3
    assert len(combined.decisions) == 2
    assert combined.summary["markouts_ticks"][1_000] == 3.0
    assert combined.summary["expected_net_markouts_ticks"][1_000] == 2.0
