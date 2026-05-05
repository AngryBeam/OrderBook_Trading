"""Venue-neutral execution client protocols."""

from __future__ import annotations

from typing import Protocol


class OrderResultLike(Protocol):
    success: bool
    oid: int | None
    status: str | None
    filled_qty: float
    avg_price: float | None
    error: str | None


class CancelResultLike(Protocol):
    success: bool
    oid: int | None
    error: str | None


class LimitOrderExecutionClient(Protocol):
    def place_limit_order(
        self,
        *,
        coin: str,
        is_buy: bool,
        size: float,
        price: float,
        tif: str = "Gtc",
        reduce_only: bool = False,
    ) -> OrderResultLike: ...

    def cancel_order(self, *, coin: str, oid: int) -> CancelResultLike: ...
