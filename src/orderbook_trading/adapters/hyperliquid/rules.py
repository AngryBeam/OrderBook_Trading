"""Hyperliquid symbol and price normalization helpers."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR

from .rest import HyperliquidRestClient


@dataclass(frozen=True)
class HyperliquidSymbolInfo:
    coin: str
    asset_id: int
    sz_decimals: int
    tick_size: float
    maker_fee_bps: float
    taker_fee_bps: float

    @property
    def step_size(self) -> float:
        return 10.0 ** (-self.sz_decimals)


def load_perp_symbol_info(client: HyperliquidRestClient, coin: str) -> HyperliquidSymbolInfo:
    """Load perp symbol metadata from Hyperliquid's regular or HIP-3 meta endpoints."""

    normalized_coin = str(coin).strip()
    coin_upper = normalized_coin.upper()
    is_hip3 = ":" in normalized_coin

    if is_hip3:
        dex_name = normalized_coin.split(":", 1)[0]
        payload = client._post("/info", {"type": "meta", "dex": dex_name})
        universe = payload.get("universe", []) if isinstance(payload, dict) else []
        for asset_id, asset in enumerate(universe):
            if str(asset.get("name", "")).upper() == coin_upper:
                book = client.get_l2_book(normalized_coin)
                return HyperliquidSymbolInfo(
                    coin=normalized_coin,
                    asset_id=100000 + _perp_dex_index(client, dex_name) * 10000 + asset_id,
                    sz_decimals=int(asset.get("szDecimals", 0) or 0),
                    tick_size=infer_tick_size_from_book(book) or 0.001,
                    maker_fee_bps=0.29,
                    taker_fee_bps=0.29,
                )
        raise ValueError(f"Symbol {coin} not found in Hyperliquid meta universe for dex {dex_name}")

    payload = client.get_meta()
    universe = payload.get("universe", []) if isinstance(payload, dict) else []
    for asset_id, asset in enumerate(universe):
        if str(asset.get("name", "")).upper() == coin_upper:
            book = client.get_l2_book(normalized_coin)
            return HyperliquidSymbolInfo(
                coin=coin_upper,
                asset_id=asset_id,
                sz_decimals=int(asset.get("szDecimals", 0) or 0),
                tick_size=infer_tick_size_from_book(book) or 1.0,
                maker_fee_bps=1.44,
                taker_fee_bps=1.44,
            )
    raise ValueError(f"Symbol {coin} not found in Hyperliquid meta universe")


def quantize_size(size: float, sz_decimals: int) -> float:
    """Floor size to the venue's size precision."""

    step = Decimal(str(10.0 ** (-sz_decimals)))
    value = Decimal(str(size))
    units = (value / step).to_integral_value(rounding=ROUND_FLOOR)
    return float(units * step)


def infer_tick_size_from_book(book: dict) -> float | None:
    """Infer minimum observed price increment from current order-book levels."""

    levels = book.get("levels", [[], []])
    diffs: list[float] = []
    for side in levels[:2]:
        prices = []
        for level in side[:25]:
            if not isinstance(level, dict):
                continue
            px = level.get("px")
            if px is None:
                continue
            prices.append(Decimal(str(px)))
        for left, right in zip(prices, prices[1:], strict=False):
            diff = abs(left - right)
            if diff > 0:
                diffs.append(float(diff))
    if not diffs:
        return None
    return min(diffs)


def _perp_dex_index(client: HyperliquidRestClient, dex_name: str) -> int:
    payload = client._post("/info", {"type": "perpDexs"})
    if not isinstance(payload, list):
        raise ValueError("perpDexs response did not return a list")
    for index, item in enumerate(payload):
        if isinstance(item, dict) and str(item.get("name", "")).lower() == dex_name.lower():
            return index
    raise ValueError(f"DEX {dex_name} not found in perpDexs response")


def normalize_limit_price(price: float, *, sz_decimals: int, is_spot: bool = False) -> float:
    """Normalize limit price to Hyperliquid venue precision.

    Matches the behavior used in the MarketMaker_Spread Hyperliquid integration.
    """

    if price <= 0:
        raise ValueError("price must be positive")
    sig_rounded = float(f"{price:.5g}")
    max_decimals = (8 if is_spot else 6) - sz_decimals
    return round(sig_rounded, max(0, max_decimals))


def extract_best_bid_ask(book: dict) -> tuple[float, float]:
    """Return best bid and ask from an l2Book payload."""

    levels = book.get("levels", [[], []])
    bids = levels[0] if len(levels) > 0 else []
    asks = levels[1] if len(levels) > 1 else []
    if not bids or not asks:
        raise ValueError("book payload does not contain both bid and ask levels")
    best_bid = float(bids[0]["px"] if isinstance(bids[0], dict) else bids[0][0])
    best_ask = float(asks[0]["px"] if isinstance(asks[0], dict) else asks[0][0])
    return best_bid, best_ask
