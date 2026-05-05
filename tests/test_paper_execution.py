from orderbook_trading.execution.paper import PaperExecutionClient


def test_paper_execution_client_places_cancels_and_marks_terminal() -> None:
    client = PaperExecutionClient()

    placed = client.place_limit_order(
        coin="BTC",
        is_buy=True,
        size=0.01,
        price=100.0,
        tif="Alo",
        reduce_only=False,
    )
    assert placed.success is True
    assert placed.oid == 1
    assert placed.status == "NEW"

    canceled = client.cancel_order(coin="BTC", oid=1)
    assert canceled.success is True

    second = client.place_limit_order(
        coin="BTC",
        is_buy=False,
        size=0.01,
        price=101.0,
        tif="Gtc",
        reduce_only=True,
    )
    client.mark_terminal(second.oid)

    canceled_terminal = client.cancel_order(coin="BTC", oid=int(second.oid))
    assert canceled_terminal.success is False
    assert canceled_terminal.error == "unknown_or_terminal_order"

