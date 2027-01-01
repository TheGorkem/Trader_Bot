"""Forex, altın ve hisse fiyatları. Kaynak: Twelve Data, ücretsiz anahtar gerekir.

Ücretsiz plan dakikada 8, günde 800 istek verir ve yalnızca kişisel kullanım içindir:
bot başkalarına açılırsa bu veriler gösterilemez.
"""
import re
import time
from dataclasses import dataclass

import httpx
import pandas as pd

from market_data import MarketDataError, UnknownSymbolError

URL = "https://api.twelvedata.com/time_series"
CACHE_SECONDS = 600
CURRENCIES = {"USD", "EUR", "GBP", "JPY", "CHF", "TRY", "AUD", "CAD", "NZD", "NOK", "SEK",
              "DKK", "PLN", "HUF", "CZK", "ZAR", "MXN", "SGD", "HKD", "CNH", "XAU", "XAG"}
METALS = {"altın": "XAU/USD", "altin": "XAU/USD", "gümüş": "XAG/USD", "gumus": "XAG/USD"}


class MissingKeyError(MarketDataError):
    """TWELVE_DATA_API_KEY ayarlanmamış."""


class RateLimitError(MarketDataError):
    """Ücretsiz planın istek sınırı doldu."""


@dataclass(frozen=True)
class Quote:
    name: str
    currency: str
    candles: pd.DataFrame  # kapanmış saatlik mumlar, eskiden yeniye
    last: float  # açık mum dahil son fiyat
    decimals: int = 2

    def price(self, value):
        return f"{value:,.{self.decimals}f} {self.currency}".rstrip()


def forex_pair(text):
    """eurusd -> EUR/USD, altın -> XAU/USD. Forex değilse None."""
    if text.lower() in METALS:
        return METALS[text.lower()]
    match = re.fullmatch(r"([A-Z]{3})[/-]?([A-Z]{3})", text.upper())
    if match and match[1] != match[2] and set(match.groups()) <= CURRENCIES:
        return f"{match[1]}/{match[2]}"
    return None


class Quotes:
    def __init__(self, http, key, clock=time.monotonic):
        self._http, self._key, self._clock = http, key, clock
        self._cache = {}

    async def candles(self, symbol, now=None):
        if not self._key:
            raise MissingKeyError("TWELVE_DATA_API_KEY yok")
        saved = self._cache.get(symbol)
        if saved and self._clock() - saved[0] <= CACHE_SECONDS:
            return saved[1]
        quote = self._parse(symbol, await self._fetch(symbol), now or pd.Timestamp.now(tz="UTC"))
        self._cache[symbol] = (self._clock(), quote)
        return quote

    async def _fetch(self, symbol):
        try:
            response = await self._http.get(
                URL, headers={"Authorization": f"apikey {self._key}"},
                params={"symbol": symbol, "interval": "1h", "outputsize": 100, "timezone": "UTC"})
            body = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise MarketDataError(f"Twelve Data: {error!r}") from error
        if isinstance(body, dict) and body.get("values"):
            return body
        code = body.get("code") if isinstance(body, dict) else None
        if code in (400, 404):
            raise UnknownSymbolError(symbol)
        if code == 429:
            raise RateLimitError("Twelve Data istek sınırı")
        raise MarketDataError(f"Twelve Data: HTTP {response.status_code}, kod {code}")

    @staticmethod
    def _parse(symbol, body, now):
        try:
            rows = body["values"][::-1]
            times = pd.to_datetime([row["datetime"] for row in rows], utc=True)
            closes = pd.DataFrame({"close": [float(row["close"]) for row in rows]}, index=times)
            meta = body["meta"]
        except (KeyError, TypeError, ValueError) as error:
            raise MarketDataError("Beklenmeyen Twelve Data yanıtı") from error
        exchange = meta.get("exchange")
        return Quote(
            name=f"{symbol} ({exchange})" if exchange else symbol,
            currency=meta.get("currency", ""),
            candles=closes[closes.index + pd.Timedelta(hours=1) <= now],
            last=closes["close"].iloc[-1],
            decimals=4 if "/" in symbol and symbol not in METALS.values() else 2)
