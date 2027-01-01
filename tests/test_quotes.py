import httpx
import pandas as pd
import pytest

from market_data import MarketDataError, UnknownSymbolError
from quotes import MissingKeyError, Quotes, RateLimitError, forex_pair

NOW = pd.Timestamp("2027-01-04 12:30", tz="UTC")


def series(hours=3, **meta):
    last = NOW.floor("h")
    return {"meta": {"symbol": "AAPL", "currency": "USD", "exchange": "NASDAQ", **meta},
            "values": [{"datetime": f"{last - pd.Timedelta(hours=i):%Y-%m-%d %H:%M:%S}",
                        "open": "1", "high": "1", "low": "1", "close": str(100 - i)}
                       for i in range(hours)], "status": "ok"}


def quotes(handler, key="k", clock=lambda: 0):
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return Quotes(http, key, clock=clock)


@pytest.mark.parametrize("text,expected", [
    ("eurusd", "EUR/USD"), ("EUR/USD", "EUR/USD"), ("usd-try", "USD/TRY"), ("xauusd", "XAU/USD"),
    ("altın", "XAU/USD"), ("altin", "XAU/USD"), ("ALTIN", "XAU/USD"), ("gümüş", "XAG/USD"),
    ("btctry", None), ("eurusdt", None), ("usdtry/", None), ("aapl", None), ("usdusd", None)])
def test_forex_pair(text, expected):
    assert forex_pair(text) == expected


async def test_only_closed_candles_are_returned_oldest_first():
    result = await quotes(lambda r: httpx.Response(200, json=series())).candles("AAPL", NOW)
    assert list(result.candles["close"]) == [98.0, 99.0]  # 12:00 mumu hâlâ açık
    assert result.name == "AAPL (NASDAQ)"
    assert result.currency == "USD"


async def test_key_is_sent_in_the_header_not_the_address():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=series())

    await quotes(handler, key="gizli").candles("AAPL", NOW)
    assert seen[0].headers["Authorization"] == "apikey gizli"
    assert "gizli" not in str(seen[0].url)


async def test_repeated_questions_use_the_cache_for_ten_minutes():
    calls, now = [], [0]

    def handler(request):
        calls.append(1)
        return httpx.Response(200, json=series())

    q = quotes(handler, clock=lambda: now[0])
    await q.candles("AAPL", NOW)
    now[0] = 599
    await q.candles("AAPL", NOW)
    assert len(calls) == 1
    now[0] = 601
    await q.candles("AAPL", NOW)
    assert len(calls) == 2


@pytest.mark.parametrize("status,body,error", [
    (404, {"code": 404, "status": "error", "message": "symbol not found"}, UnknownSymbolError),
    (200, {"code": 400, "status": "error", "message": "**symbol** is invalid"}, UnknownSymbolError),
    (429, {"code": 429, "status": "error"}, RateLimitError),
    (200, {"code": 401, "status": "error"}, MarketDataError),
    (200, {"meta": {}}, MarketDataError),
    (200, [], MarketDataError)])
async def test_errors(status, body, error):
    with pytest.raises(error) as caught:
        await quotes(lambda r: httpx.Response(status, json=body)).candles("NOPE", NOW)
    assert type(caught.value) is error


async def test_without_a_key_nothing_is_requested():
    def handler(request):
        raise AssertionError("istek gitmemeli")

    with pytest.raises(MissingKeyError):
        await quotes(handler, key="").candles("AAPL", NOW)
