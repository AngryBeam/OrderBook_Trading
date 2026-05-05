"""Strategy and runtime defaults for the OrderBook_Trading V1 pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StrategyConfig:
    """Config values aligned to the starter blueprint's V1 defaults."""

    strategy_profile: str = "default"
    symbol: str = "BTC"
    depth_cap: int = 25
    trade_tape_maxlen: int = 100_000
    windows_ms: list[int] = field(default_factory=lambda: [100, 500, 2_000, 300_000, 1_800_000])

    tick_size: float = 1.0
    imbalance_lambda: float = 0.35
    max_spread_ticks: float = 2.0
    max_spread_over_recent_median: float = 0.0
    recent_spread_window_ms: int = 300_000
    stale_after_ms: float = 2_000.0
    use_recv_time_for_freshness: bool = False

    # Feature thresholds from the starter rule tables.
    imbalance_trigger: float = 0.12
    microprice_skew_trigger_ticks: float = 0.08
    avi_trigger: float = 0.10
    setup_gate_mode: str = "count"
    setup_min_conditions: int = 4
    min_fill_prob_passive: float = 0.60
    use_passive_fill_prob_hard_gate: bool = True
    passive_entry_score: float = 1.2
    aggressive_entry_score: float = 1.6
    allow_aggressive_entries: bool = True
    balanced_passive_only: bool = False
    balanced_passive_score_boost: float = 0.0
    hold_passive_entries_until_toxic: bool = False
    cancel_score: float = 0.4
    urgent_exit_score: float = -0.8
    max_order_age_ms: int = 1_200
    max_entry_eta_ms: int = 1_200
    reprice_interval_ms: int = 75
    max_chase_count: int = 4
    hard_stop_ticks: float = 3.0
    take_profit_ticks: float = 1.0
    max_position_holding_ms: int = 0
    exit_no_trade_after_ms: int = 0
    exit_illiquid_after_ms: int = 0
    exit_adverse_ticks: float = 0.0
    exit_on_toxic_regime: bool = False
    max_daily_loss: float = 50.0
    maker_fee_bps: float = 1.44
    taker_fee_bps: float = 1.44
    aggressive_slippage_ticks: float = 0.0
    adverse_cost_ticks: float = 1.0
    score_to_expected_move_ticks: float = 3.0
    min_expected_move_over_spread: float = 0.0

    # Signal scaling.
    ofi_scale: float = 10.0
    avi_scale: float = 0.10
    depletion_edge_scale_ms: float = 500.0
    spoof_toxic_threshold: float = 0.70
    absorption_threshold: float = 15.0
    illiquid_trade_count_500ms: int = 1

    # Queue and execution assumptions.
    queue_cancel_credit: float = 0.50
    queue_fill_horizon_ms: int = 2_000
    base_order_qty: float = 0.001
    max_position_qty: float = 0.002
