"""Hareketli ortalama kesişimine dayalı al / sat / bekle sinyali."""
from dataclasses import dataclass

BUY = "AL"
SELL = "SAT"
WAIT = "BEKLE"


@dataclass(frozen=True)
class Signal:
    action: str
    trend: str  # "up", "down" ya da "flat"
    close: float
    short_average: float
    long_average: float


def moving_average_signal(candles, short_window=5, long_window=20):
    """Son kapanmış mumda kesişim varsa AL ya da SAT, yoksa BEKLE döndürür.

    Kesişimi görmek için son iki mumun ortalamaları gerekir. Veri buna yetmiyorsa
    None döner.
    """
    if len(candles) < long_window + 1:
        return None

    close = candles["close"]
    short = close.rolling(short_window).mean()
    long = close.rolling(long_window).mean()
    now = short.iloc[-1] - long.iloc[-1]
    before = short.iloc[-2] - long.iloc[-2]

    if now > 0 and before <= 0:
        action = BUY
    elif now < 0 and before >= 0:
        action = SELL
    else:
        action = WAIT

    trend = "up" if now > 0 else "down" if now < 0 else "flat"
    return Signal(action, trend, close.iloc[-1], short.iloc[-1], long.iloc[-1])
