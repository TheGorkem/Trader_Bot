"""Stratejileri gerçek Binance fiyatlarıyla karşılaştırır: python compare_strategies.py

Seçim 2021-2024 döneminde yapılır, sonuç seçimde kullanılmayan 2025-2026 döneminde
okunur. Sonuca bakıp strateji ya da dönem değiştirmek bu ayrımı geçersiz kılar.
"""
import asyncio

import httpx
import pandas as pd

from backtest import breakout_positions, run_backtest, sma_positions

BASE_URL = "https://data-api.binance.vision"
SYMBOLS = ("BTCUSDT", "BNBUSDT", "ETHUSDT", "DOGEUSDT", "SOLUSDT")
START, SPLIT, END = (pd.Timestamp(d, tz="UTC") for d in ("2021-01-01", "2025-01-01", "2026-12-31"))
COST = 0.0015  # varsayım: işlem başına %0,10 komisyon + %0,05 fiyat kayması
HOUR_MS = 3_600_000
HOLD = "Al ve tut"
STRATEGIES = {
    "Ortalama 5/20": (sma_positions, 5, 20),
    "Ortalama 20/100": (sma_positions, 20, 100),
    "Ortalama 50/200": (sma_positions, 50, 200),
    "Kırılım 20/10": (breakout_positions, 20, 10),
    "Kırılım 55/20": (breakout_positions, 55, 20),
}


async def download(client, limit, symbol):
    async def page(start):
        async with limit:
            response = await client.get("/api/v3/klines", params={
                "symbol": symbol, "interval": "1h", "startTime": start, "limit": 1000,
                "endTime": min(start + 1000 * HOUR_MS, end) - 1})
            response.raise_for_status()
            return response.json()

    start, end = (int(t.timestamp() * 1000) for t in (START, END))
    pages = await asyncio.gather(*(page(t) for t in range(start, end, 1000 * HOUR_MS)))
    data = pd.DataFrame([row[:5] for rows in pages for row in rows],
                        columns=["open_time", "open", "high", "low", "close"])
    data["open_time"] = pd.to_datetime(data["open_time"], unit="ms", utc=True)
    return data.astype({c: float for c in ("open", "high", "low", "close")})


async def download_all():
    limit = asyncio.Semaphore(8)
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30) as client:
        return {s: await download(client, limit, s) for s in SYMBOLS}


def resample(candles, timeframe):
    return candles.set_index("open_time").resample(timeframe).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna().reset_index()


def evaluate(data, strategy, first, last, cost):
    """Parayı coinlere eşit böler; ortalama Sharpe, toplam getiri ve işlem sayısı döndürür."""
    results = []
    for candles in data.values():
        # Pozisyonlar tüm veride hesaplanır ki dönemin başında ortalamalar hazır olsun.
        if strategy == HOLD:
            positions = pd.Series(1, index=candles.index)
        else:
            rule, a, b = STRATEGIES[strategy]
            positions = rule(candles, a, b)
        period = (candles["open_time"] >= first) & (candles["open_time"] < last)
        results.append(run_backtest(candles[period], positions[period], cost))
    daily = [(1 + r.returns).resample("1D").prod() - 1 for r in results]
    sharpe = sum(d.mean() / d.std() * 365 ** 0.5 for d in daily) / len(daily)
    total = sum(r.total_return for r in results) / len(results)
    return sharpe, total, sum(r.trades for r in results)


def main():
    hourly = asyncio.run(download_all())
    rows = []
    for timeframe in ("1h", "4h", "1D"):
        data = {s: resample(c, timeframe) for s, c in hourly.items()}
        for strategy in (*STRATEGIES, HOLD):
            sharpe, before, _ = evaluate(data, strategy, START, SPLIT, COST)
            _, after, trades = evaluate(data, strategy, SPLIT, END, COST)
            _, free, _ = evaluate(data, strategy, SPLIT, END, 0)
            rows.append((timeframe, strategy, sharpe, before, after, free, trades))
    table = pd.DataFrame(rows, columns=[
        "mum", "strateji", "2021-24 Sharpe", "2021-24 getiri", "2025-26 getiri",
        "2025-26 komisyonsuz", "2025-26 işlem"])
    print(table.round(2).to_string(index=False))
    chosen = table[table["strateji"] != HOLD].nlargest(1, "2021-24 Sharpe").iloc[0]
    print(f"\n2021-24'e göre seçilen: {chosen['strateji']} ({chosen['mum']}), "
          f"2025-26 getirisi {chosen['2025-26 getiri']:.0%}")


if __name__ == "__main__":
    main()
