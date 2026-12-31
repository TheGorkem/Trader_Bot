"""Haber tonunun stratejiye katkısını geçmişte sınar: python compare_news.py

Kurallar ve başarı ölçütü sonuçlar görülmeden yazıldı. Haber puanı, son 3 günün haber
tonunun son 90 güne göre kaç standart sapma iyi ya da kötü olduğudur.

  Haber freni     : Kırılım + BTC filtresi, puan -1'in altındayken tamamen nakit
  Haber filtresi  : Kırılım, BTC filtresi yerine puan 0'ın üstündeyken
  Yalnızca haber  : puan 0'ın üstündeyken BTC, değilse nakit

Başarı ölçütü: 2018-20 ve 2025-26'nın ikisinde de maliyet sonrası kâr, "al ve tut"tan ve
haber kullanmayan "Kırılım + BTC filtresi"nden yüksek Sharpe, 2 kat maliyette de kâr.
"""
import asyncio

import httpx
import pandas as pd

from compare_portfolios import COST, PERIODS, download_all, sharpe_interval, summarize
from news import fetch_tone, news_score
from portfolio import _breakout, _share, filtered_breakout_weights, hold, run_portfolio

BASE = "Haber yok (Kırılım + BTC)"
TESTS = ("2018-20", "2025-26")


def news_strategies(closes, score):
    base = filtered_breakout_weights(closes)
    good = score > 0
    only_btc = pd.DataFrame(0.0, index=closes.index, columns=closes.columns)
    only_btc["BTCUSDT"] = good.astype(float)
    return {
        BASE: base,
        "Haber freni": base.mul(~(score < -1), axis=0),
        "Haber filtresi": _breakout(closes, 20, 10).mul(_share(closes) * good, axis=0),
        "Yalnızca haber": only_btc,
    }


async def download_tone(first_year=2017, last_year=2026):
    parts = []
    async with httpx.AsyncClient() as client:
        for year in range(first_year, last_year + 1):
            parts.append(await fetch_tone(
                client, pd.Timestamp(f"{year}-01-01"), pd.Timestamp(f"{year}-12-31 23:59:59")))
            await asyncio.sleep(6)
    return pd.concat(parts)


def report(opens, closes, tone):
    days = closes.index
    print(f"Haber tonu eksik gün: {len(days.difference(tone.index))} / {len(days)}\n")
    score = news_score(tone.reindex(days).ffill(limit=3))
    strategies = news_strategies(closes, score)

    results, streams = {}, {}
    for period, (first, last) in PERIODS.items():
        o, c = opens[first:last], closes[first:last]
        results["Al ve tut", period] = summarize(hold(o, c, COST), 1)
        for name, targets in strategies.items():
            returns, turnover = run_portfolio(o, c, targets[first:last], COST)
            row = summarize(returns, turnover)
            row["getiri, 2x maliyet"] = (
                1 + run_portfolio(o, c, targets[first:last], 2 * COST)[0]).prod() - 1
            results[name, period], streams[name, period] = row, returns
    print(pd.DataFrame(results).T.round(2).to_string(), "\n")

    for name in list(strategies)[1:]:
        passed = all(
            results[name, p]["getiri"] > 0 and results[name, p]["getiri, 2x maliyet"] > 0
            and results[name, p]["Sharpe"] > results["Al ve tut", p]["Sharpe"]
            and results[name, p]["Sharpe"] > results[BASE, p]["Sharpe"] for p in TESTS)
        low, high = sharpe_interval(pd.concat([streams[name, p] for p in TESTS]))
        print(f"{name}: {'GEÇTİ' if passed else 'KALDI'}, "
              f"sınama Sharpe %90 aralığı {low:.2f} ile {high:.2f}")

    # Bugünün haberi yarını söylüyor mu, yoksa bugünün fiyatını mı anlatıyor?
    moves = closes["BTCUSDT"].pct_change(fill_method=None)
    print("\nHaber puanının BTC getirisiyle ilişkisi (-1 ile 1 arası, 0 ilişki yok):")
    for period, (first, last) in PERIODS.items():
        s = score[first:last]
        print(f"  {period}: önceki 3 gün {s.corr(moves.rolling(3).sum()[first:last]):+.2f}, "
              f"ertesi gün {s.corr(moves.shift(-1)[first:last]):+.2f}")


def main():
    opens, closes = asyncio.run(download_all())
    report(opens, closes, asyncio.run(download_tone()))


if __name__ == "__main__":
    main()
