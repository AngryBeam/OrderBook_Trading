"""Pure order and strategy state helpers."""

from __future__ import annotations

from orderbook_trading.execution.models import OrderState, StrategyState


TERMINAL_ORDER_STATES: set[OrderState] = {"FILLED", "CANCELED", "REJECTED"}


def is_terminal_order_state(state: OrderState) -> bool:
    return state in TERMINAL_ORDER_STATES


def transition_order_state(current: OrderState, event: str, *, remaining_qty: float | None = None) -> OrderState:
    """Apply a single order lifecycle event to an order state."""

    if current in TERMINAL_ORDER_STATES:
        return current

    if event == "SUBMIT":
        return "SUBMITTING" if current == "NEW" else current
    if event == "ACK":
        return "WORKING" if current == "SUBMITTING" else current
    if event == "REJECT":
        return "REJECTED"
    if event == "CANCEL_REQUEST":
        if current in {"SUBMITTING", "WORKING", "PARTIAL"}:
            return "CANCEL_PENDING"
        return current
    if event == "CANCEL_ACK":
        if current in {"SUBMITTING", "WORKING", "PARTIAL", "CANCEL_PENDING"}:
            return "CANCELED"
        return current
    if event == "FILL":
        if remaining_qty is not None and remaining_qty <= 0:
            return "FILLED"
        if current in {"SUBMITTING", "WORKING", "PARTIAL", "CANCEL_PENDING"}:
            return "PARTIAL"
        return current
    raise ValueError(f"Unknown order event {event}")


def derive_strategy_state(
    *,
    position_qty: float,
    has_working_entry: bool,
    has_working_exit: bool,
    halted: bool,
) -> StrategyState:
    """Derive the high-level strategy state from inventory and working orders."""

    if halted:
        return "HALTED"
    if has_working_exit:
        return "WORKING_EXIT"
    if has_working_entry:
        return "WORKING_ENTRY"
    if position_qty > 0:
        return "LONG_ACTIVE"
    if position_qty < 0:
        return "SHORT_ACTIVE"
    return "FLAT"
