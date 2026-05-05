"""Explicit OMS wrapper with local order state and position accounting."""

from __future__ import annotations

import time
import uuid

from orderbook_trading.execution.interfaces import LimitOrderExecutionClient
from orderbook_trading.execution.models import Position, WorkingOrder
from orderbook_trading.execution.order_state_machine import is_terminal_order_state, transition_order_state


class ExecutionManager:
    """Local order manager around the Hyperliquid SDK wrapper."""

    def __init__(self, adapter: LimitOrderExecutionClient, symbol: str):
        self.adapter = adapter
        self.symbol = symbol
        self.working_orders: dict[str, WorkingOrder] = {}
        self._venue_to_client_order_id: dict[str, str] = {}
        self.position = Position(symbol=symbol)

    def place_entry(self, side: str, price: float, qty: float, post_only: bool, tag: str) -> str:
        return self._place(side=side, price=price, qty=qty, post_only=post_only, tag=tag, is_entry=True)

    def place_exit(self, side: str, price: float, qty: float, post_only: bool, tag: str) -> str:
        return self._place(side=side, price=price, qty=qty, post_only=post_only, tag=tag, is_entry=False)

    def replace(self, client_order_id: str, new_price: float, new_qty: float | None = None) -> str | None:
        working = self.working_orders.get(client_order_id)
        if working is None or is_terminal_order_state(working.state):
            return None
        replacement_qty = new_qty if new_qty is not None else working.remaining_qty
        if replacement_qty <= 0:
            return None
        if not self.cancel(client_order_id):
            return None
        new_client_order_id = self._place(
            side=working.side,
            price=new_price,
            qty=replacement_qty,
            post_only=working.is_post_only,
            tag=working.tag,
            is_entry=working.is_entry,
        )
        replacement = self.working_orders[new_client_order_id]
        replacement.chase_count = working.chase_count + 1
        replacement.last_reprice_ts = int(time.time() * 1_000)
        return new_client_order_id

    def cancel(self, client_order_id: str) -> bool:
        working = self.working_orders.get(client_order_id)
        if working is None or working.venue_order_id is None or is_terminal_order_state(working.state):
            return False
        working.state = transition_order_state(working.state, "CANCEL_REQUEST")
        result = self.adapter.cancel_order(coin=self.symbol, oid=int(working.venue_order_id))
        if result.success:
            self.on_cancel_ack({"oid": result.oid, "timestamp": int(time.time() * 1_000)})
            return True
        return False

    def on_order_ack(self, event: dict) -> WorkingOrder | None:
        venue_order_id = str(event.get("oid") or event.get("order_id") or event.get("exchange_order_id") or "")
        client_order_id = self._venue_to_client_order_id.get(venue_order_id)
        if not client_order_id:
            return None
        working = self.working_orders.get(client_order_id)
        if working is None:
            return None
        working.venue_order_id = venue_order_id
        working.ack_ts = int(event.get("timestamp") or time.time() * 1_000)
        working.state = transition_order_state(working.state, "ACK")
        return working

    def on_fill(self, event: dict) -> WorkingOrder | None:
        venue_order_id = str(event.get("oid") or event.get("order_id") or "")
        client_order_id = self._venue_to_client_order_id.get(venue_order_id)
        if not client_order_id:
            return None

        working = self.working_orders.get(client_order_id)
        if working is None:
            return None

        fill_qty = float(event.get("sz") or event.get("size") or 0.0)
        fill_price = float(event.get("px") or event.get("price") or 0.0)
        if fill_qty <= 0 or fill_price <= 0:
            return working

        cumulative_filled = min(working.qty, working.cum_filled_qty + fill_qty)
        if cumulative_filled > 0:
            notional_before = working.cum_filled_qty * working.avg_fill_price
            notional_after = notional_before + fill_qty * fill_price
            working.avg_fill_price = notional_after / cumulative_filled
        working.cum_filled_qty = cumulative_filled
        working.remaining_qty = max(0.0, working.qty - working.cum_filled_qty)
        working.state = transition_order_state(working.state, "FILL", remaining_qty=working.remaining_qty)
        if working.remaining_qty <= 0:
            working.done_ts = int(event.get("time") or event.get("timestamp") or time.time() * 1_000)

        self._apply_fill_to_position(side=working.side, fill_qty=fill_qty, fill_price=fill_price)
        return working

    def on_cancel_ack(self, event: dict) -> WorkingOrder | None:
        venue_order_id = str(event.get("oid") or event.get("order_id") or event.get("exchange_order_id") or "")
        client_order_id = self._venue_to_client_order_id.get(venue_order_id)
        if not client_order_id:
            return None
        working = self.working_orders.get(client_order_id)
        if working is None:
            return None
        working.state = transition_order_state(working.state, "CANCEL_ACK")
        working.done_ts = int(event.get("timestamp") or time.time() * 1_000)
        return working

    def apply_open_orders_snapshot(self, orders: list[dict], *, snapshot_ts: int | None = None) -> None:
        """Use venue open-order truth to mark submitted orders as working."""

        now_ts = snapshot_ts if snapshot_ts is not None else int(time.time() * 1_000)
        for order in orders:
            venue_order_id = str(order.get("oid") or order.get("orderId") or "")
            if not venue_order_id:
                continue
            client_order_id = self._venue_to_client_order_id.get(venue_order_id)
            if not client_order_id:
                continue
            working = self.working_orders.get(client_order_id)
            if working is None or is_terminal_order_state(working.state):
                continue
            working.ack_ts = now_ts
            working.state = transition_order_state(working.state, "ACK")
            working.price = float(order.get("limitPx") or order.get("price") or working.price)
            open_qty = order.get("sz")
            if open_qty is None:
                orig_qty = float(order.get("origQty") or working.qty)
                executed_qty = float(order.get("executedQty") or 0.0)
                open_qty = max(0.0, orig_qty - executed_qty)
            working.remaining_qty = float(open_qty)

    def apply_position_snapshot(self, *, qty: float, avg_price: float) -> None:
        self.position.qty = qty
        self.position.avg_price = avg_price if qty != 0 else 0.0
        if qty > 0:
            self.position.side = "BUY"
        elif qty < 0:
            self.position.side = "SELL"
        else:
            self.position.side = None

    def get_open_orders(self) -> list[WorkingOrder]:
        return [
            order
            for order in self.working_orders.values()
            if not is_terminal_order_state(order.state)
        ]

    def get_working_entry(self) -> WorkingOrder | None:
        for order in self.get_open_orders():
            if order.is_entry:
                return order
        return None

    def get_working_exit(self) -> WorkingOrder | None:
        for order in self.get_open_orders():
            if not order.is_entry:
                return order
        return None

    def _place(self, *, side: str, price: float, qty: float, post_only: bool, tag: str, is_entry: bool) -> str:
        client_order_id = uuid.uuid4().hex[:16]
        submit_ts = int(time.time() * 1_000)
        working = WorkingOrder(
            client_order_id=client_order_id,
            venue_order_id=None,
            symbol=self.symbol,
            side=side,
            price=price,
            qty=qty,
            remaining_qty=qty,
            state="NEW",
            is_entry=is_entry,
            is_post_only=post_only,
            submit_ts=submit_ts,
            tag=tag,
        )
        working.state = transition_order_state(working.state, "SUBMIT")
        self.working_orders[client_order_id] = working

        tif = "Alo" if post_only else "Gtc"
        result = self.adapter.place_limit_order(
            coin=self.symbol,
            is_buy=side == "BUY",
            size=qty,
            price=price,
            tif=tif,
            reduce_only=not is_entry,
        )
        if not result.success:
            working.state = transition_order_state(working.state, "REJECT")
            working.reject_reason = result.error or ""
            working.done_ts = submit_ts
            return client_order_id

        working.venue_order_id = str(result.oid) if result.oid is not None else None
        if working.venue_order_id is not None:
            self._venue_to_client_order_id[working.venue_order_id] = client_order_id
        working.ack_ts = submit_ts
        if result.status == "FILLED":
            if result.filled_qty > 0 and result.avg_price is not None:
                self.on_fill(
                    {
                        "oid": result.oid,
                        "px": result.avg_price,
                        "sz": result.filled_qty,
                        "timestamp": submit_ts,
                    }
                )
            else:
                working.state = transition_order_state(working.state, "FILL", remaining_qty=0.0)
                working.done_ts = submit_ts
        else:
            working.state = transition_order_state(working.state, "ACK")
        return client_order_id

    def _apply_fill_to_position(self, *, side: str, fill_qty: float, fill_price: float) -> None:
        signed_fill_qty = fill_qty if side == "BUY" else -fill_qty
        current_qty = self.position.qty
        current_avg = self.position.avg_price

        if current_qty == 0 or current_qty * signed_fill_qty > 0:
            new_qty = current_qty + signed_fill_qty
            notional = abs(current_qty) * current_avg + abs(signed_fill_qty) * fill_price
            self.position.qty = new_qty
            self.position.avg_price = notional / abs(new_qty) if new_qty != 0 else 0.0
        else:
            close_qty = min(abs(current_qty), abs(signed_fill_qty))
            if current_qty > 0:
                self.position.realized_pnl += close_qty * (fill_price - current_avg)
            else:
                self.position.realized_pnl += close_qty * (current_avg - fill_price)
            new_qty = current_qty + signed_fill_qty
            self.position.qty = new_qty
            if new_qty == 0:
                self.position.avg_price = 0.0
            elif current_qty * new_qty < 0:
                self.position.avg_price = fill_price

        if self.position.qty > 0:
            self.position.side = "BUY"
        elif self.position.qty < 0:
            self.position.side = "SELL"
        else:
            self.position.side = None
