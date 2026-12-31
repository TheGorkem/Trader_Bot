"""Parasız canlı deneme: "Kırılım + BTC filtresi" stratejisinin sanal portföyü.

Sonuç her seferinde başlangıç tarihinden bu yana kapanmış günlerden hesaplanır. Bot
kapalı kaldıysa da eksik gün oluşmaz. Denemenin anlamlı kalması için başlangıç tarihi,
strateji ve coin listesi deneme sürerken değiştirilmemeli.
"""
import asyncio

import pandas as pd

from market_data import fetch_closed_candles
from portfolio import SYMBOLS, filtered_breakout_weights, hold, run_portfolio

START = pd.Timestamp("2027-01-01", tz="UTC")
CAPITAL = 10_000
COST = 0.0015  # varsayım: işlem başına %0,10 komisyon + %0,05 fiyat kayması


async def fetch_table(http):
    frames = await asyncio.gather(
        *(fetch_closed_candles(http, s, interval="1d", limit=1000) for s in SYMBOLS))
    data = pd.concat({s: f.set_index("open_time")[["open", "close"]]
                      for s, f in zip(SYMBOLS, frames)}, axis=1).sort_index()
    return data.xs("open", axis=1, level=1), data.xs("close", axis=1, level=1)


def _names(row):
    return ", ".join(symbol.removesuffix("USDT") for symbol in row.index[row])


def render(opens, closes):
    targets = filtered_breakout_weights(closes)
    now, before = targets.iloc[-1] > 0, targets.iloc[-2] > 0
    lines = ["🧪 Parasız deneme (gerçek para kullanılmıyor)", ""]
    if (now & ~before).any():
        lines.append(f"🟢 AL: {_names(now & ~before)}")
    if (before & ~now).any():
        lines.append(f"🔴 SAT: {_names(before & ~now)}")
    if (now == before).all():
        lines.append("Bugün yeni işlem yok.")
    lines += [f"Elde: {_names(now) or 'yok, tamamı nakit'}", ""]

    o, c = opens[START:], closes[START:]
    if o.empty:
        lines.append("Sonuç takibi 1 Ocak 2027'de (UTC) başlıyor.")
        return "\n".join(lines)
    result = (1 + run_portfolio(o, c, targets[START:], COST)[0]).prod()
    held = (1 + hold(o, c, COST)).prod()
    lines += [f"{len(o)} günlük sonuç (1 Ocak 2027'den beri):",
              f"Sanal portföy: {CAPITAL * result:,.0f} USDT (%{(result - 1) * 100:+.1f})",
              f"Al ve tut: {CAPITAL * held:,.0f} USDT (%{(held - 1) * 100:+.1f})"]
    return "\n".join(lines)


async def paper_report(http):
    return render(*await fetch_table(http))
