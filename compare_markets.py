"""Stratejileri forex ve ABD hisselerinde sınar: python compare_markets.py [--fetch]

Stratejiler, ayarlar, dönemler ve başarı ölçütü sonuçlar görülmeden yazıldı.

Başarı ölçütü: 2010-18 ve 2019-26 dönemlerinin ikisinde de
  1. maliyet sonrası getiri artı olmalı,
  2. Sharpe "al ve tut"tan yüksek olmalı,
  3. maliyet iki katına çıkınca da getiri artı kalmalı.
Hiçbir dönem strateji seçmek ya da ayar yapmak için kullanılmaz.

Fiyatlar Twelve Data'dan gelir ve data/ klasöründe tutulur. Ücretsiz plan yalnızca iç
kullanım içindir; data/ GitHub'a konmaz. --fetch için TWELVEDATA_API_KEY gerekir (Authorization
başlığını ağ katmanı ekliyorsa herhangi bir değer yeter).
"""
import os
import sys
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from markets import STRATEGIES, YEAR, run

DATA = Path(__file__).parent / "data"
PERIODS = {"2010-18": ("2010-01-01", "2018-12-31"), "2019-26": ("2019-01-01", "2026-12-30")}

FOREX = ("EUR/USD", "GBP/USD", "AUD/USD", "NZD/USD", "USD/JPY", "USD/CHF", "USD/CAD")
# Dow Jones'un 2010 başındaki 30 üyesi: sonradan endeksten çıkanlar da dahil, yani liste bugünkü
# kazananlardan seçilmedi. Bugünkü kodlar: HWM = eski Alcoa, MDLZ = Kraft, RTX = United Technologies.
STOCKS = ("MMM", "HWM", "AXP", "T", "BAC", "BA", "CAT", "CVX", "CSCO", "KO", "DD", "XOM", "GE", "HPQ",
          "HD", "INTC", "IBM", "JNJ", "JPM", "MDLZ", "MCD", "MRK", "MSFT", "PFE", "PG", "TRV", "RTX",
          "VZ", "WMT", "DIS")
SECTORS = ("XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY")

# Veri düzeltmeleri. DD'nin 2017 öncesi geçmişi DuPont değil Dow Chemical'a ait; serviste eski
# DuPont verisi olmadığı için olduğu gibi kaldı.
CROSSES = {"EUR/USD": "EUR/JPY", "GBP/USD": "GBP/JPY"}
EVENTS = {"MDLZ": ("2012-10-02",), "HPQ": ("2015-11-02",), "XLF": ("2016-09-19",),
          "DD": ("2019-06-03", True)}

# Varsayımlar, işlem yönü başına: forex yarım makas + kayma, hisse makas + kayma.
FOREX_COST, STOCK_COST = 0.0001, 0.0005
MARKUP = 0.01  # aracı kurumun gecelik taşımaya eklediği yıllık pay, varsayım

# Merkez bankası faizlerinin yaklaşık yıllık ortalaması, %, 2010-2026. Taşıma maliyeti bunların
# farkından tahmin edilir; aracı kurumların gerçek geçmiş swap oranları değildir.
RATES = {
    "USD": (.13, .13, .13, .13, .13, .13, .4, 1.0, 1.8, 2.2, .4, .13, 1.7, 5.0, 5.1, 4.2, 3.7),
    "EUR": (.4, .9, .2, .1, .1, -.1, -.3, -.4, -.4, -.4, -.5, -.5, 0, 3.2, 3.6, 2.2, 2.2),
    "GBP": (.5, .5, .5, .5, .5, .5, .4, .3, .6, .75, .2, .1, 1.5, 4.7, 5.1, 4.2, 3.9),
    "JPY": (.1, .1, .1, .1, .1, .1, 0, -.1, -.1, -.1, -.1, -.1, -.1, -.1, .1, .5, 1.0),
    "AUD": (4.35, 4.7, 3.7, 2.75, 2.5, 2.1, 1.75, 1.5, 1.5, 1.2, .3, .1, 1.3, 3.9, 4.35, 3.9, 4.2),
    "NZD": (2.75, 2.6, 2.5, 2.5, 3.1, 3.1, 2.1, 1.75, 1.75, 1.4, .4, .35, 2.2, 5.3, 5.2, 3.1, 2.5),
    "CHF": (.2, .1, 0, 0, 0, -.75, -.75, -.75, -.75, -.75, -.75, -.75, -.2, 1.5, 1.3, .1, 0),
    "CAD": (.6, 1.0, 1.0, 1.0, 1.0, .65, .5, .7, 1.45, 1.75, .5, .25, 1.9, 4.75, 4.5, 2.7, 2.3),
}


def fetch(symbols):
    DATA.mkdir(exist_ok=True)
    key = os.environ.get("TWELVEDATA_API_KEY", "ortam-ekler")
    with httpx.Client(base_url="https://api.twelvedata.com", timeout=60,
                      headers={"Authorization": f"apikey {key}"}) as client:
        for symbol in symbols:
            path = DATA / f"{symbol.replace('/', '')}.csv"
            if path.exists():
                continue
            body = client.get("/time_series", params={
                "symbol": symbol, "interval": "1day", "outputsize": 5000, "adjust": "all",
                "order": "asc", "end_date": "2026-12-31"}).json()
            if body.get("status") != "ok":
                raise SystemExit(f"{symbol}: {body.get('message')}")
            pd.DataFrame(body["values"]).to_csv(path, index=False)
            time.sleep(8)  # dakikada en çok 8 istek


def read(symbol):
    frame = pd.read_csv(DATA / f"{symbol.replace('/', '')}.csv", index_col="datetime",
                        parse_dates=True)[["open", "close"]]
    return frame[frame.index.dayofweek < 5]  # pazar akşamı mumları


def splice(old, new, market):
    """Eski kodun geçmişini yeniye ekler; aradaki eksik günlerde piyasa kadar hareket varsayılır."""
    drift = market["close"].asof(new.index[0]) / market["close"].asof(old.index[-1])
    gap = market.loc[(market.index > old.index[-1]) & (market.index < new.index[0])]
    filled = gap / market["close"].asof(old.index[-1]) * old["close"].iloc[-1]
    scale = new["open"].iloc[0] / (old["close"].iloc[-1] * drift)
    return pd.concat([pd.concat([old, filled]) * scale, new])


def repair_event(frame, market, day, stale_open=False):
    """Düzeltilmemiş bölünmede o günkü sahte sıçramayı piyasanın aynı günkü hareketiyle değiştirir.

    stale_open: o günün açılışı da eski ölçekte kalmışsa açılış da birlikte ölçeklenir.
    """
    day, field = pd.Timestamp(day), "close" if stale_open else "open"
    before = frame.index < day
    market_move = market[field][day] / market["close"][market.index < day].iloc[-1]
    factor = frame[field][day] / (frame["close"][before].iloc[-1] * market_move)
    fixed = frame.copy()
    fixed.loc[before] *= factor
    if stale_open:
        fixed.loc[day, "open"] *= factor
    return fixed


def clean(symbol):
    """Stratejiler çalıştırılmadan önce bulunan veri hatalarını düzeltir."""
    if symbol in CROSSES:  # bu iki paritenin kapanışları diğer paritelerle aynı saatte alınmamış
        return (read(CROSSES[symbol]) / read("USD/JPY")).dropna()
    if symbol == "HWM":  # eski Alcoa, 2016-11 öncesi AA kodunda; 18 Ekim satırı yeni AA'ya ait
        old = read("AA")[:"2016-10-19"].drop(pd.Timestamp("2016-10-18"))
        return splice(old, read("HWM"), read("SPY"))
    if symbol in EVENTS:
        return repair_event(read(symbol), read("SPY"), *EVENTS[symbol])
    return read(symbol)


def load(symbols, source=clean):
    data = pd.concat({s: source(s) for s in symbols}, axis=1).sort_index().dropna()  # ortak günler
    return data.xs("open", axis=1, level=1), data.xs("close", axis=1, level=1)


def carry_table(index, pairs):
    yearly = pd.DataFrame(RATES, index=range(2010, 2027))
    diff = pd.DataFrame({p: yearly[p[:3]] - yearly[p[4:]] for p in pairs}) / 100
    return diff.reindex(index.year).bfill().set_axis(index)


def sharpe(returns):
    return returns.mean() / returns.std() * YEAR ** 0.5


def summarize(returns, turnover=np.nan):
    equity = np.concatenate([[1.0], (1 + returns).cumprod()])
    return {"getiri": equity[-1] - 1, "yıllık": equity[-1] ** (YEAR / len(returns)) - 1,
            "Sharpe": sharpe(returns),
            "en büyük düşüş": (equity / np.maximum.accumulate(equity) - 1).min(),
            "işlem hacmi": turnover}


def sharpe_interval(returns, block=20, draws=4000):
    values = returns.to_numpy()
    starts = np.random.default_rng(0).integers(0, len(values) - block, (draws, len(values) // block))
    samples = values[(starts[..., None] + np.arange(block)).reshape(draws, -1)]
    return np.percentile(samples.mean(axis=1) / samples.std(axis=1) * YEAR ** 0.5, [5, 95])


def hold(opens, closes, cost):
    equity = (closes / opens.iloc[0]).mean(axis=1) * (1 - cost)
    equity.iloc[-1] *= 1 - cost
    return equity / equity.shift(1).fillna(1) - 1


def forex_hold(opens, carry, cost):
    """Dolara karşı 7 para birimini eşit ağırlıkla tutar; faiz farkını alır, aracı payı ödemez."""
    side = [1 if p.endswith("USD") else -1 for p in opens]
    targets = pd.DataFrame([np.array(side) / len(side)] * len(opens), opens.index, opens.columns)
    return run(opens, opens, targets, cost, carry)[0]


def evaluate(title, opens, closes, market, short, target, cost, carry=None, markup=0.0):
    rows, tests = {}, {}
    for period, (a, b) in PERIODS.items():
        o, c = opens[a:b], closes[a:b]
        base = forex_hold(o, carry, cost) if short else hold(o, c, cost)
        rows["Al ve tut", period] = summarize(base)
        for name, strategy in STRATEGIES.items():
            weights = strategy(closes, market, short, target)[a:b]
            returns, turnover = run(o, c, weights, cost, carry, markup)
            row = summarize(returns, turnover)
            for label, k, m in (("2x maliyet", 2 * cost, 2 * markup), ("maliyetsiz", 0, 0)):
                row[label] = (1 + run(o, c, weights, k, carry, m)[0]).prod() - 1
            rows[name, period] = row
            tests.setdefault(name, []).append(returns)
    table = pd.DataFrame(rows).T
    print(f"\n== {title}: {closes.shape[1]} sembol, {closes.index[0]:%Y-%m-%d}..{closes.index[-1]:%Y-%m-%d}")
    print(table.round(3).to_string())
    for name in STRATEGIES:
        passed = all(table.loc[(name, p), "getiri"] > 0 and table.loc[(name, p), "2x maliyet"] > 0
                     and table.loc[(name, p), "Sharpe"] > table.loc[("Al ve tut", p), "Sharpe"]
                     for p in PERIODS)
        low, high = sharpe_interval(pd.concat(tests[name]))
        print(f"{name}: {'GEÇTİ' if passed else 'KALDI'}, Sharpe %90 aralığı {low:.2f} ile {high:.2f}")
    return table


def main():
    if "--fetch" in sys.argv:
        fetch(FOREX + tuple(CROSSES.values()) + ("SPY", "AA") + STOCKS + SECTORS)
    o, c = load(FOREX)
    evaluate("Forex", o, c, None, True, 0.08, FOREX_COST, carry_table(o.index, FOREX), MARKUP)
    for title, symbols in (("ABD hisseleri", STOCKS), ("Sektör fonları", SECTORS)):
        o, c = load(symbols + ("SPY",))
        evaluate(title, o[list(symbols)], c[list(symbols)], c["SPY"], False, 0.20, STOCK_COST)


if __name__ == "__main__":
    main()
