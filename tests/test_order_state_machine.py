from orderbook_trading.execution.order_state_machine import derive_strategy_state, transition_order_state


def test_transition_order_state_happy_path() -> None:
    state = transition_order_state("NEW", "SUBMIT")
    state = transition_order_state(state, "ACK")
    state = transition_order_state(state, "FILL", remaining_qty=0.001)
    assert state == "PARTIAL"
    state = transition_order_state(state, "FILL", remaining_qty=0.0)
    assert state == "FILLED"


def test_derive_strategy_state_priority() -> None:
    assert derive_strategy_state(position_qty=0.0, has_working_entry=False, has_working_exit=False, halted=False) == "FLAT"
    assert derive_strategy_state(position_qty=0.001, has_working_entry=False, has_working_exit=False, halted=False) == "LONG_ACTIVE"
    assert derive_strategy_state(position_qty=-0.001, has_working_entry=False, has_working_exit=False, halted=False) == "SHORT_ACTIVE"
    assert derive_strategy_state(position_qty=0.0, has_working_entry=True, has_working_exit=False, halted=False) == "WORKING_ENTRY"
    assert derive_strategy_state(position_qty=0.001, has_working_entry=False, has_working_exit=True, halted=False) == "WORKING_EXIT"
    assert derive_strategy_state(position_qty=0.0, has_working_entry=False, has_working_exit=False, halted=True) == "HALTED"

