"""Execution-side models from the blueprint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Side = Literal["BUY", "SELL"]
OrderState = Literal["NEW", "SUBMITTING", "WORKING", "PARTIAL", "FILLED", "CANCEL_PENDING", "CANCELED", "REJECTED"]
StrategyState = Literal["FLAT", "WORKING_ENTRY", "LONG_ACTIVE", "SHORT_ACTIVE", "WORKING_EXIT", "HALTED"]


@dataclass
class WorkingOrder:
    client_order_id: str
    venue_order_id: str | None
    symbol: str
    side: Side
    price: float
    qty: float
    remaining_qty: float
    state: OrderState
    is_entry: bool
    is_post_only: bool
    submit_ts: int
    ack_ts: int | None = None
    done_ts: int | None = None
    last_reprice_ts: int | None = None
    chase_count: int = 0
    tag: str = ""
    cum_filled_qty: float = 0.0
    avg_fill_price: float = 0.0
    reject_reason: str = ""


@dataclass
class Position:
    symbol: str
    qty: float = 0.0
    avg_price: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    side: Side | None = None
