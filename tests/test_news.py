import httpx
import numpy as np
import pandas as pd
import pytest

from market_data import MarketDataError
from news import Headline, fetch_headlines, fetch_tone, news_score, news_text


def tone(values):
    return pd.Series([float(v) for v in values],
                     index=pd.date_range("2024-01-01", periods=len(values), tz="UTC"))


def test_score_is_empty_until_there_is_enough_history():
    score = news_score(tone(np.sin(range(100))))
    assert score.iloc[:89].isna().all()
    assert score.iloc[89:].notna().all()


def test_score_is_negative_when_news_turns_worse_than_usual():
    assert news_score(tone([*np.tile([0, 1], 60), -5, -5, -5])).iloc[-1] < -1


def test_score_is_positive_when_news_turns_better_than_usual():
    assert news_score(tone([*np.tile([0, 1], 60), 5, 5, 5])).iloc[-1] > 1


def test_score_does_not_change_when_future_days_are_added():
    values = np.random.default_rng(3).normal(size=300)
    full = news_score(tone(values))
    pd.testing.assert_series_equal(news_score(tone(values[:200])), full[:200], check_freq=False)


def client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_tone_is_read_by_day():
    body = {"timeline": [{"series": "Average Tone", "data": [
        {"date": "20240101T000000Z", "value": -0.5}, {"date": "20240102T000000Z", "value": 1.25}]}]}
    async with client(lambda r: httpx.Response(200, json=body)) as c:
        result = await fetch_tone(c, pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2024-01-03", tz="UTC"))
    assert list(result) == [-0.5, 1.25]
    assert result.index[1] == pd.Timestamp("2024-01-02", tz="UTC")


async def test_headlines_drop_repeats():
    body = {"articles": [
        {"title": "Bitcoin falls", "url": "https://a.test/1", "domain": "a.test"},
        {"title": "Bitcoin falls ", "url": "https://b.test/1", "domain": "b.test"},
        {"title": "ETF news", "url": "https://c.test/1", "domain": "c.test"}]}
    async with client(lambda r: httpx.Response(200, json=body)) as c:
        result = await fetch_headlines(c, count=5)
    assert result == [Headline("Bitcoin falls", "https://a.test/1", "a.test"),
                      Headline("ETF news", "https://c.test/1", "c.test")]


@pytest.mark.parametrize("response", [
    httpx.Response(429, text="Please limit requests"), httpx.Response(200, text="Please limit requests"),
    httpx.Response(200, json=[])])
async def test_bad_answers_are_market_data_errors(response, monkeypatch):
    monkeypatch.setattr("news.RETRY_SECONDS", 0)
    async with client(lambda r: response) as c:
        with pytest.raises(MarketDataError):
            await fetch_headlines(c)


async def test_a_dropped_connection_is_retried(monkeypatch):
    monkeypatch.setattr("news.RETRY_SECONDS", 0)
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("reset")
        return httpx.Response(200, json={"articles": []})

    async with client(handler) as c:
        assert await fetch_headlines(c) == []


def test_news_text_shows_tone_and_headlines():
    text = news_text(-1.4, [Headline("Bitcoin falls", "https://a.test/1", "a.test")],
                     pd.Timestamp("2027-01-05 21:30", tz="UTC"))
    assert "olumsuz" in text
    assert "Bitcoin falls (a.test)\nhttps://a.test/1" in text
    assert "6 Ocak 00:30" in text  # Türkiye saati
    assert "GDELT" in text


@pytest.mark.parametrize("score,word", [
    (1.2, "olumlu"), (0.3, "her zamanki gibi"), (float("nan"), "hesaplanamadı")])
def test_news_text_describes_the_tone(score, word):
    assert word in news_text(score, [], pd.Timestamp("2027-01-05", tz="UTC"))
