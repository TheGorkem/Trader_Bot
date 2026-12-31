"""Günlük portföy stratejilerini gerçek Binance fiyatlarıyla sınar: python compare_portfolios.py

Stratejiler, ayarları ve başarı ölçütü sonuçlar görülmeden yazıldı.

Başarı ölçütü: 2018-20 ve 2025-26 dönemlerinin ikisinde de
  1. maliyet sonrası getiri artı olmalı,
  2. Sharpe "al ve tut"tan yüksek olmalı,
  3. maliyet iki katına çıkınca da getiri artı kalmalı.

Sınırlar: Coin listesi bugün seçildi; tamamen batmış coinler eksik olabilir ve bu
sonuçları iyi gösterir. 2018-20 daha önce hiç kullanılmadı, 2025-26'nın genel yönü ise
ilk turda görüldü.
"""
import asyncio

import httpx
import numpy as np
import pandas as pd

from portfolio import (
    YEAR, ensemble_weights, filtered_breakout_weights, momentum_weights, run_portfolio,
    volatility_trend_weights,
)

BASE_URL = "https://data-api.binance.vision"
SYMBOLS = tuple(f"{c}USDT" for c in (
    "BTC", "ETH", "BNB", "XRP", "ADA", "LTC", "NEO", "EOS", "IOTA", "QTUM", "TRX", "XLM",
    "ETC", "LINK", "DOGE", "SOL", "AVAX", "DOT"))
END = pd.Timestamp("2026-12-31", tz="UTC")
PERIODS = {"2018-20": ("2018-07-01", "2020-12-31"), "2021-24": ("2021-01-01", "2024-12-31"),
           "2025-26": ("2025-01-01", "2026-12-30")}
COST = 0.0015  # varsayım: işlem başına %0,10 komisyon + %0,05 fiyat kayması
STRATEGIES = {
    "Kırılım + BTC filtresi": filtered_breakout_weights,
    "Oynaklık ayarlı trend": volatility_trend_weights,
    "Kırılım topluluğu": ensemble_weights,
    "En güçlü 3 coin": momentum_weights,
}


async def download(client, symbol):
    rows, start = [], 0
    while True:
        response = await client.get("/api/v3/klines", params={
            "symbol": symbol, "interval": "1d", "startTime": start, "limit": 1000,
            "endTime": int(END.timestamp() * 1000) - 1})
        response.raise_for_status()
        page = response.json()
        rows += page
        if len(page) < 1000:
            break
        start = page[-1][0] + 1
    index = pd.to_datetime([r[0] for r in rows], unit="ms", utc=True)
    return pd.DataFrame({"open": [float(r[1]) for r in rows],
                         "close": [float(r[4]) for r in rows]}, index=index)


async def download_all():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30) as client:
        frames = await asyncio.gather(*(download(client, s) for s in SYMBOLS))
    data = pd.concat(dict(zip(SYMBOLS, frames)), axis=1)
    data = data.reindex(pd.date_range(data.index[0], data.index[-1], freq="D"))
    return data.xs("open", axis=1, level=1), data.xs("close", axis=1, level=1)


def sharpe(returns):
    return returns.mean() / returns.std() * YEAR ** 0.5


def hold(opens, closes, cost):
    """Dönem başında listede olan coinlere eşit böler ve dönem sonuna kadar tutar."""
    listed = opens.columns[opens.iloc[0].notna()]
    equity = (closes[listed].ffill() / opens[listed].iloc[0]).mean(axis=1) * (1 - cost)
    equity.iloc[-1] *= 1 - cost
    return equity / equity.shift(1).fillna(1) - 1


def summarize(returns, turnover):
    equity = np.concatenate([[1.0], (1 + returns).cumprod()])
    return {"getiri": equity[-1] - 1, "Sharpe": sharpe(returns),
            "en büyük düşüş": (equity / np.maximum.accumulate(equity) - 1).min(),
            "işlem hacmi": turnover}


def sharpe_interval(returns, block=20, draws=4000):
    """Günleri 20'şer günlük bloklarla yeniden örnekleyip %90 aralığı verir."""
    values = returns.to_numpy()
    starts = np.random.default_rng(0).integers(
        0, len(values) - block, (draws, len(values) // block))
    samples = values[(starts[..., None] + np.arange(block)).reshape(draws, -1)]
    ratios = samples.mean(axis=1) / samples.std(axis=1) * YEAR ** 0.5
    return np.percentile(ratios, [5, 95])


def main():
    opens, closes = asyncio.run(download_all())
    print("Veri:", {s[:-4]: f"{closes[s].first_valid_index():%Y-%m}..{closes[s].last_valid_index():%Y-%m}"
                    for s in SYMBOLS}, "\n")
    results = {}
    for period, (first, last) in PERIODS.items():
        o, c = opens[first:last], closes[first:last]
        results["Al ve tut", period] = summarize(hold(o, c, COST), 1)
        for name, strategy in STRATEGIES.items():
            targets = strategy(closes)[first:last]
            row = summarize(*run_portfolio(o, c, targets, COST))
            row["getiri, 2x maliyet"] = (1 + run_portfolio(o, c, targets, 2 * COST)[0]).prod() - 1
            results[name, period] = row
    print(pd.DataFrame(results).T.round(2).to_string(), "\n")

    for name, strategy in STRATEGIES.items():
        passed = all(
            results[name, p]["getiri"] > 0 and results[name, p]["getiri, 2x maliyet"] > 0
            and results[name, p]["Sharpe"] > results["Al ve tut", p]["Sharpe"]
            for p in ("2018-20", "2025-26"))
        tests = [run_portfolio(opens[a:b], closes[a:b], strategy(closes)[a:b], COST)[0]
                 for a, b in (PERIODS["2018-20"], PERIODS["2025-26"])]
        low, high = sharpe_interval(pd.concat(tests))
        print(f"{name}: {'GEÇTİ' if passed else 'KALDI'}, "
              f"sınama Sharpe %90 aralığı {low:.2f} ile {high:.2f}")


if __name__ == "__main__":
    main()
