"""Core data types from the blueprint's Phase 1 scaffolding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Side = Literal["BUY", "SELL"]


@dataclass(frozen=True)
class BookLevel:
    price: float
    qty: float


@dataclass(frozen=True)
class BookSnapshot:
    symbol: str
    bids: list[tuple[float, float]]
    asks: list[tuple[float, float]]
    seq: int
    exchange_ts: int
    recv_ts: int
    mono_ts: int


@dataclass(frozen=True)
class BookDelta:
    symbol: str
    bids: list[tuple[float, float]]
    asks: list[tuple[float, float]]
    seq_start: int
    seq_end: int
    checksum: int | None
    exchange_ts: int
    recv_ts: int
    mono_ts: int


@dataclass(frozen=True)
class TradePrint:
    symbol: str
    price: float
    qty: float
    side: Side | None
    exchange_ts: int
    recv_ts: int
    mono_ts: int
