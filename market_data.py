"""Binance'in herkese açık fiyat verisi. API anahtarı gerekmez."""
import re
import time

import httpx
import pandas as pd

# Yalnızca herkese açık piyasa verisi sunan resmi adres:
# https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only
BASE_URL = "https://data-api.binance.vision"
QUOTES = ("USDT", "USDC", "FDUSD", "TRY", "EUR")
INVALID_SYMBOL_CODE = -1121


class MarketDataError(Exception):
    """Veri alınamadı."""


class UnknownSymbolError(MarketDataError):
    """Binance'te böyle bir işlem çifti yok."""


def normalize_symbol(text):
    """Kullanıcının yazdığını Binance çiftine çevirir: btc -> BTCUSDT."""
    match = re.fullmatch(r"([A-Z0-9]{1,15})(?:[/-]([A-Z0-9]{2,10}))?", text.upper())
    if not match:
        raise UnknownSymbolError(text)
    base, quote = match.groups()
    if quote:
        return base + quote
    if any(base.endswith(q) and base != q for q in QUOTES):
        return base
    return base + "USDT"


async def _get(client, path, params):
    try:
        response = await client.get(path, params=params)
        body = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise MarketDataError(f"{path}: {error!r}") from error
    if response.is_success:
        return body
    if isinstance(body, dict) and body.get("code") == INVALID_SYMBOL_CODE:
        raise UnknownSymbolError(params["symbol"])
    raise MarketDataError(f"{path}: HTTP {response.status_code} {body}")


async def fetch_price(client, symbol):
    body = await _get(client, "/api/v3/ticker/price", {"symbol": symbol})
    try:
        return float(body["price"])
    except (KeyError, TypeError, ValueError) as error:
        raise MarketDataError(f"Beklenmeyen fiyat yanıtı: {body}") from error


async def fetch_closed_candles(client, symbol, interval="1h", limit=100, now_ms=None):
    """Yalnızca kapanmış mumları döndürür; açık mumun fiyatı hâlâ değişebilir."""
    rows = await _get(client, "/api/v3/klines",
                      {"symbol": symbol, "interval": interval, "limit": limit})
    if now_ms is None:
        now_ms = time.time() * 1000
    try:
        closed = [row for row in rows if row[6] < now_ms]
        return pd.DataFrame({
            "open_time": pd.to_datetime([row[0] for row in closed], unit="ms", utc=True),
            "open": [float(row[1]) for row in closed],
            "high": [float(row[2]) for row in closed],
            "low": [float(row[3]) for row in closed],
            "close": [float(row[4]) for row in closed],
            "volume": [float(row[5]) for row in closed],
        })
    except (IndexError, TypeError, ValueError) as error:
        raise MarketDataError("Beklenmeyen mum yanıtı") from error
