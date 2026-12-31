import httpx
import numpy as np
import pandas as pd
import pytest

from market_data import MarketDataError
from paper import START, fetch_table, paper_report, render
from portfolio import SYMBOLS

DAY = 86_400_000


def prices(last_day, crash=False):
    """BTC ve ETH yükselir; crash ise ETH son gün sert düşer."""
    days = pd.date_range(end=last_day, periods=150, tz="UTC")
    closes = pd.DataFrame({"BTCUSDT": np.linspace(100, 200, 150),
                           "ETHUSDT": np.linspace(10, 20, 150)}, index=days)
    opens = closes.shift(1).fillna(closes)
    if crash:
        closes.iloc[-1, 1] = 5
    return opens, closes


def test_before_the_start_there_is_no_result_yet():
    text = render(*prices(START - pd.Timedelta(days=1)))
    assert "1 Ocak 2027" in text
    assert "USDT:" not in text


def test_result_is_compared_with_holding():
    text = render(*prices(START + pd.Timedelta(days=30)))
    assert "Sanal portföy" in text
    assert "Al ve tut" in text
    assert "Elde: BTC, ETH" in text


def test_first_day_only_waits_for_the_first_trade():
    assert "Sanal portföy: 10,000 USDT (%+0.0)" in render(*prices(START))


def test_a_sale_is_announced():
    text = render(*prices(START + pd.Timedelta(days=30), crash=True))
    assert "SAT: ETH" in text
    assert "Elde: BTC" in text


def test_a_quiet_day_says_so():
    assert "Bugün yeni işlem yok" in render(*prices(START + pd.Timedelta(days=30)))


def client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test")


def daily(request):
    rows = [[i * DAY, "1", "1", "1", str(1 + i / 100), "1", (i + 1) * DAY - 1,
             "1", 1, "1", "1", "0"] for i in range(150)]
    return httpx.Response(200, json=rows)


async def test_table_covers_every_coin():
    async with client(daily) as c:
        opens, closes = await fetch_table(c)
    assert tuple(closes.columns) == SYMBOLS
    assert len(opens) == 150


async def test_one_missing_coin_stops_the_report():
    # Eksik bir coin diğerlerinin payını değiştirir, sonuç yanlış olur.
    def handler(request):
        if request.url.params["symbol"] == "ADAUSDT":
            return httpx.Response(500)
        return daily(request)

    async with client(handler) as c:
        with pytest.raises(MarketDataError):
            await paper_report(c)
