"""Binance USD-M symbol metadata helpers."""

from __future__ import annotations

from dataclasses import dataclass

from .rest import BinanceUsdmRestClient


@dataclass(frozen=True)
class BinanceUsdmSymbolInfo:
    symbol: str
    base_asset: str
    quote_asset: str
    margin_asset: str
    tick_size: float
    step_size: float
    min_notional: float
    price_precision: int
    quantity_precision: int


def load_usdm_symbol_info(client: BinanceUsdmRestClient, symbol: str) -> BinanceUsdmSymbolInfo:
    normalized_symbol = str(symbol).strip().upper()
    payload = client.get_exchange_info()
    symbols = payload.get("symbols", []) if isinstance(payload, dict) else []
    for entry in symbols:
        if str(entry.get("symbol", "")).upper() != normalized_symbol:
            continue
        filters = {item.get("filterType"): item for item in entry.get("filters", []) if isinstance(item, dict)}
        price_filter = filters.get("PRICE_FILTER", {})
        lot_filter = filters.get("LOT_SIZE", {})
        min_notional_filter = filters.get("MIN_NOTIONAL", {})
        return BinanceUsdmSymbolInfo(
            symbol=normalized_symbol,
            base_asset=str(entry.get("baseAsset", "")),
            quote_asset=str(entry.get("quoteAsset", "")),
            margin_asset=str(entry.get("marginAsset", "")),
            tick_size=float(price_filter.get("tickSize", 0.0) or 0.0),
            step_size=float(lot_filter.get("stepSize", 0.0) or 0.0),
            min_notional=float(min_notional_filter.get("notional", 0.0) or 0.0),
            price_precision=int(entry.get("pricePrecision", 0) or 0),
            quantity_precision=int(entry.get("quantityPrecision", 0) or 0),
        )
    raise ValueError(f"Symbol {symbol} not found in Binance USD-M exchangeInfo")
