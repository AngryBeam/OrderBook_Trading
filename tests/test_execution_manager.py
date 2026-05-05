from dataclasses import dataclass

from orderbook_trading.execution.execution_manager import ExecutionManager


@dataclass(frozen=True)
class _FakeOrderResult:
    success: bool
    oid: int | None = None
    status: str | None = "RESTING"
    filled_qty: float = 0.0
    avg_price: float | None = None
    error: str | None = None
    raw_response: dict | None = None


@dataclass(frozen=True)
class _FakeCancelResult:
    success: bool
    oid: int | None = None
    error: str | None = None
    raw_response: dict | None = None


class _FakeAdapter:
    def __init__(self) -> None:
        self.next_oid = 1
        self.canceled_oids: list[int] = []

    def place_limit_order(self, *, coin: str, is_buy: bool, size: float, price: float, tif: str, reduce_only: bool) -> _FakeOrderResult:
        oid = self.next_oid
        self.next_oid += 1
        return _FakeOrderResult(success=True, oid=oid, status="RESTING")

    def cancel_order(self, *, coin: str, oid: int) -> _FakeCancelResult:
        self.canceled_oids.append(oid)
        return _FakeCancelResult(success=True, oid=oid)


def test_execution_manager_tracks_fill_and_position() -> None:
    manager = ExecutionManager(_FakeAdapter(), symbol="BTC")
    client_order_id = manager.place_entry(side="BUY", price=100.0, qty=0.002, post_only=True, tag="entry")
    order = manager.working_orders[client_order_id]

    assert order.state == "WORKING"
    assert order.venue_order_id == "1"

    manager.on_fill({"oid": 1, "px": 100.0, "sz": 0.001, "time": 1_000})
    order = manager.working_orders[client_order_id]
    assert order.state == "PARTIAL"
    assert order.remaining_qty == 0.001
    assert manager.position.qty == 0.001
    assert manager.position.avg_price == 100.0

    manager.on_fill({"oid": 1, "px": 100.0, "sz": 0.001, "time": 1_100})
    assert manager.working_orders[client_order_id].state == "FILLED"
    assert manager.position.qty == 0.002


def test_execution_manager_replace_cancels_and_recreates() -> None:
    adapter = _FakeAdapter()
    manager = ExecutionManager(adapter, symbol="BTC")
    first = manager.place_entry(side="SELL", price=101.0, qty=0.002, post_only=True, tag="entry")
    second = manager.replace(first, new_price=100.5)

    assert second is not None
    assert adapter.canceled_oids == [1]
    assert manager.working_orders[first].state == "CANCELED"
    assert manager.working_orders[second].price == 100.5
    assert manager.working_orders[second].chase_count == 1


def test_execution_manager_accepts_binance_order_shapes() -> None:
    manager = ExecutionManager(_FakeAdapter(), symbol="ETHUSDC")
    client_order_id = manager.place_entry(side="BUY", price=100.0, qty=0.01, post_only=True, tag="entry")
    order = manager.working_orders[client_order_id]

    manager.apply_open_orders_snapshot(
        [
            {
                "orderId": 1,
                "price": "100.0",
                "origQty": "0.01",
                "executedQty": "0.004",
            }
        ]
    )
    assert order.remaining_qty == 0.006

    manager.on_order_ack({"order_id": 1, "timestamp": 1_000})
    manager.on_cancel_ack({"order_id": 1, "timestamp": 1_100})
    assert manager.working_orders[client_order_id].state == "CANCELED"


def test_execution_manager_apply_position_snapshot_sets_side() -> None:
    manager = ExecutionManager(_FakeAdapter(), symbol="ETHUSDC")
    manager.apply_position_snapshot(qty=-0.02, avg_price=123.45)
    assert manager.position.qty == -0.02
    assert manager.position.avg_price == 123.45
    assert manager.position.side == "SELL"
