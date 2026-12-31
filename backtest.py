"""Stratejileri geçmiş mumlarda komisyon dahil sınar.

Yalnızca alım yönlü çalışır: pozisyon 1 ise coinde, 0 ise nakitte. Karar mumun
kapanışında verilir, işlem bir sonraki mumun açılışında yapılır.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class BacktestResult:
    total_return: float
    max_drawdown: float
    trades: int
    returns: pd.Series  # mum başına, maliyet düşülmüş getiri


def sma_positions(candles, short_window, long_window):
    close = candles["close"]
    short = close.rolling(short_window).mean()
    long = close.rolling(long_window).mean()
    return (short > long).astype(int)


def breakout_positions(candles, entry_window, exit_window):
    """Önceki en yüksek kapanış aşılınca girer, önceki en düşüğün altında çıkar."""
    close = candles["close"]
    state = pd.Series(np.nan, index=close.index)
    state[close < close.rolling(exit_window).min().shift()] = 0
    state[close > close.rolling(entry_window).max().shift()] = 1
    return state.ffill().fillna(0).astype(int)


def run_backtest(candles, positions, cost):
    """cost: her alış ya da satışta ödenen oran (komisyon + fiyat kayması)."""
    held = np.concatenate([[0], np.asarray(positions)[:-1]])
    prices = np.append(candles["open"].to_numpy(), candles["close"].iloc[-1])
    changes = np.abs(np.diff(held, prepend=0))
    growth = np.where(held == 1, prices[1:] / prices[:-1], 1.0) * (1 - cost) ** changes
    growth[-1] *= (1 - cost) ** held[-1]

    equity = np.concatenate([[1.0], np.cumprod(growth)])
    drawdown = equity / np.maximum.accumulate(equity) - 1
    return BacktestResult(
        total_return=equity[-1] - 1,
        max_drawdown=drawdown.min(),
        trades=int((np.diff(held, prepend=0) == 1).sum()),
        returns=pd.Series(growth - 1, index=pd.DatetimeIndex(candles["open_time"])),
    )
