"""Paper execution adapter with local order ids and terminal bookkeeping."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PaperOrderResult:
    success: bool
    oid: int | None
    status: str | None
    filled_qty: float
    avg_price: float | None
    error: str | None


@dataclass(frozen=True)
class PaperCancelResult:
    success: bool
    oid: int | None
    error: str | None


class PaperExecutionClient:
    """Minimal venue-neutral adapter for simulated order placement."""

    def __init__(self) -> None:
        self._next_oid = 1
        self._open_oids: set[int] = set()

    def place_limit_order(
        self,
        *,
        coin: str,
        is_buy: bool,
        size: float,
        price: float,
        tif: str = "Gtc",
        reduce_only: bool = False,
    ) -> PaperOrderResult:
        del coin, is_buy, size, price, tif, reduce_only
        oid = self._next_oid
        self._next_oid += 1
        self._open_oids.add(oid)
        return PaperOrderResult(
            success=True,
            oid=oid,
            status="NEW",
            filled_qty=0.0,
            avg_price=None,
            error=None,
        )

    def cancel_order(self, *, coin: str, oid: int) -> PaperCancelResult:
        del coin
        if oid not in self._open_oids:
            return PaperCancelResult(success=False, oid=oid, error="unknown_or_terminal_order")
        self._open_oids.discard(oid)
        return PaperCancelResult(success=True, oid=oid, error=None)

    def mark_terminal(self, oid: int | None) -> None:
        if oid is None:
            return
        self._open_oids.discard(int(oid))

