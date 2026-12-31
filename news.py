"""Kripto haberlerinin tonu ve başlıkları. Kaynak: GDELT (gdeltproject.org), anahtar gerekmez."""
import asyncio
from dataclasses import dataclass

import httpx
import pandas as pd

from market_data import MarketDataError

URL = "https://api.gdeltproject.org/api/v2/doc/doc"
QUERY = "(bitcoin OR cryptocurrency) sourcelang:english"
ATTEMPTS = 3
RETRY_SECONDS = 8  # GDELT en fazla 5 saniyede bir istek istiyor


@dataclass(frozen=True)
class Headline:
    title: str
    url: str
    source: str


async def _get(client, **params):
    for attempt in range(ATTEMPTS):
        if attempt:
            await asyncio.sleep(RETRY_SECONDS)
        try:
            response = await client.get(
                URL, params={"query": QUERY, "format": "json", **params}, timeout=60)
            response.raise_for_status()
            body = response.json()
            if isinstance(body, dict):
                return body
            error = "beklenmeyen yanıt"
        except (httpx.HTTPError, ValueError) as caught:
            error = repr(caught)
    raise MarketDataError(f"Haber verisi alınamadı: {error}")


async def fetch_tone(client, first, last):
    """Günlük ortalama haber tonu: eksi olumsuz, artı olumlu."""
    body = await _get(client, mode="timelinetone",
                      startdatetime=f"{first:%Y%m%d%H%M%S}", enddatetime=f"{last:%Y%m%d%H%M%S}")
    try:
        rows = body["timeline"][0]["data"]
        return pd.Series([float(row["value"]) for row in rows],
                         index=pd.to_datetime([row["date"] for row in rows], utc=True))
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise MarketDataError("Beklenmeyen haber tonu yanıtı") from error


async def fetch_headlines(client, count=5):
    """Son 24 saatin en ilgili başlıkları, tekrarlar atılmış."""
    body = await _get(client, mode="artlist", timespan="24h", sort="hybridrel", maxrecords=50)
    unique = {}
    for article in body.get("articles", []):
        title = " ".join(article.get("title", "").split())
        if title:
            unique.setdefault(title.lower(), Headline(title, article["url"], article["domain"]))
    return list(unique.values())[:count]


def news_score(tone, recent=3, usual=90):
    """Son günlerin tonu, son 90 güne göre kaç standart sapma iyi ya da kötü."""
    history = tone.rolling(usual)
    return (tone.rolling(recent).mean() - history.mean()) / history.std()


MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
          "Eylül", "Ekim", "Kasım", "Aralık")


def news_text(score, headlines, updated):
    if pd.isna(score):
        tone = "hesaplanamadı"
    elif score < -1:
        tone = "🔴 her zamankinden olumsuz"
    elif score > 1:
        tone = "🟢 her zamankinden olumlu"
    else:
        tone = "⚪ her zamanki gibi"
    local = updated.tz_convert("Europe/Istanbul")
    lines = ["📰 Kripto haberleri", f"Son 3 günün haber tonu: {tone}", ""]
    for headline in headlines:
        lines += [f"{headline.title} ({headline.source})", headline.url, ""]
    lines.append(f"Kaynak: GDELT, {local.day} {MONTHS[local.month - 1]} {local:%H:%M}")
    return "\n".join(lines)


async def news_report(client):
    now = pd.Timestamp.now(tz="UTC")
    tone = await fetch_tone(client, now - pd.Timedelta(days=100), now)
    await asyncio.sleep(RETRY_SECONDS)
    return news_text(news_score(tone).iloc[-1], await fetch_headlines(client), now)
