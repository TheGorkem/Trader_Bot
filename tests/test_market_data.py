import httpx
import pytest

from market_data import (
    MarketDataError,
    UnknownSymbolError,
    fetch_closed_candles,
    fetch_price,
    normalize_symbol,
)

HOUR = 3_600_000


def client(handler):
    return httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://example.test"
    )


def kline(open_time, close):
    # Binance kline satırı: https://developers.binance.com/docs/binance-spot-api-docs/rest-api
    return [open_time, "1", "2", "0.5", str(close), "10", open_time + HOUR - 1,
            "100", 5, "4", "40", "0"]


@pytest.mark.parametrize("text,expected", [
    ("btc", "BTCUSDT"),
    ("BTCUSDT", "BTCUSDT"),
    ("eth/usdt", "ETHUSDT"),
    ("eth-btc", "ETHBTC"),
    ("wbtc", "WBTCUSDT"),
    ("usdt/try", "USDTTRY"),
    ("btctry", "BTCTRY"),
    ("usdc", "USDCUSDT"),
])
def test_normalize_symbol(text, expected):
    assert normalize_symbol(text) == expected


@pytest.mark.parametrize("text", ["", "btc&limit=1", "çok", "A" * 30, "/", "a/b/c"])
def test_normalize_symbol_rejects_invalid_text(text):
    with pytest.raises(UnknownSymbolError):
        normalize_symbol(text)


async def test_candle_that_is_still_open_is_dropped():
    rows = [kline(0, 10), kline(HOUR, 20), kline(2 * HOUR, 999)]
    async with client(lambda r: httpx.Response(200, json=rows)) as c:
        df = await fetch_closed_candles(c, "BTCUSDT", now_ms=2 * HOUR + 5)
    assert list(df["close"]) == [10.0, 20.0]


async def test_candles_are_requested_for_the_given_symbol():
    seen = {}

    def handler(request):
        seen.update(request.url.params, path=request.url.path)
        return httpx.Response(200, json=[])

    async with client(handler) as c:
        await fetch_closed_candles(c, "XRPUSDT", now_ms=0)
    assert seen["path"] == "/api/v3/klines"
    assert seen["symbol"] == "XRPUSDT"
    assert seen["interval"] == "1h"


async def test_price():
    body = {"symbol": "DOGEUSDT", "price": "0.12340000"}
    async with client(lambda r: httpx.Response(200, json=body)) as c:
        assert await fetch_price(c, "DOGEUSDT") == 0.1234


async def test_unknown_symbol_is_reported_as_such():
    body = {"code": -1121, "msg": "Invalid symbol."}
    async with client(lambda r: httpx.Response(400, json=body)) as c:
        with pytest.raises(UnknownSymbolError):
            await fetch_price(c, "NOPEUSDT")


@pytest.mark.parametrize("response", [
    httpx.Response(500, text="oops"),
    httpx.Response(200, text="<html>"),
    httpx.Response(200, json={"unexpected": True}),
    httpx.Response(200, json=[]),
])
async def test_bad_price_response_is_a_market_data_error(response):
    async with client(lambda r: response) as c:
        with pytest.raises(MarketDataError):
            await fetch_price(c, "BTCUSDT")


async def test_unexpected_candle_response_is_a_market_data_error():
    async with client(lambda r: httpx.Response(200, json={"a": 1})) as c:
        with pytest.raises(MarketDataError):
            await fetch_closed_candles(c, "BTCUSDT", now_ms=0)


async def test_connection_failure_is_a_market_data_error():
    def handler(request):
        raise httpx.ConnectTimeout("slow")

    async with client(handler) as c:
        with pytest.raises(MarketDataError):
            await fetch_price(c, "BTCUSDT")
