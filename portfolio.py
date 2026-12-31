"""Günlük portföy stratejileri ve sınaması.

closes: satırları gün, sütunları coin olan kapanış tablosu; listelenmemiş günler NaN.
Her strateji aynı biçimde ağırlık döndürür (0 ile 1 arası, kalan nakit).
"""
import numpy as np
import pandas as pd

YEAR = 365
SYMBOLS = tuple(f"{c}USDT" for c in (
    "BTC", "ETH", "BNB", "XRP", "ADA", "LTC", "NEO", "EOS", "IOTA", "QTUM", "TRX", "XLM",
    "ETC", "LINK", "DOGE", "SOL", "AVAX", "DOT"))


def run_portfolio(opens, closes, targets, cost):
    """Kapanışta belirlenen ağırlıklara ertesi günün açılışında geçer.

    Günlük getirileri ve toplam işlem hacmini (sermayenin katı) döndürür.
    """
    held = targets.shift(1).where(opens.notna()).fillna(0).to_numpy()
    exits = opens.shift(-1).fillna(closes)  # listeden kalkan coin son kapanıştan satılır
    moves = (exits / opens - 1).fillna(0).to_numpy()

    weights = np.zeros(held.shape[1])
    returns, turnover = [], 0.0
    for target, move in zip(held, moves):
        traded = np.abs(target - weights).sum()
        gain = target @ move
        weights = target * (1 + move) / (1 + gain)
        returns.append((1 - cost * traded) * (1 + gain) - 1)
        turnover += traded
    returns[-1] = (1 + returns[-1]) * (1 - cost * weights.sum()) - 1
    return pd.Series(returns, index=opens.index), turnover


def hold(opens, closes, cost):
    """Dönem başında listede olan coinlere eşit böler ve dönem sonuna kadar tutar."""
    listed = opens.columns[opens.iloc[0].notna()]
    equity = (closes[listed].ffill() / opens[listed].iloc[0]).mean(axis=1) * (1 - cost)
    equity.iloc[-1] *= 1 - cost
    return equity / equity.shift(1).fillna(1) - 1


def _breakout(closes, entry_window, exit_window):
    state = pd.DataFrame(np.nan, index=closes.index, columns=closes.columns)
    state = state.mask(closes < closes.rolling(exit_window).min().shift(), 0.0)
    state = state.mask(closes > closes.rolling(entry_window).max().shift(), 1.0)
    return state.ffill().where(closes.notna()).fillna(0)


def _share(closes):
    return 1 / closes.notna().sum(axis=1).clip(lower=1)


def _calm(closes, target=0.40, window=30):
    """Oynaklık yıllık hedefi aştıkça pozisyonu küçültür, hiçbir zaman büyütmez."""
    volatility = closes.pct_change(fill_method=None).rolling(window).std() * YEAR ** 0.5
    return (target / volatility).clip(upper=1).fillna(0)


def btc_uptrend(closes, window=100):
    btc = closes["BTCUSDT"]
    return btc > btc.rolling(window).mean()


def filtered_breakout_weights(closes):
    return _breakout(closes, 20, 10).mul(_share(closes) * btc_uptrend(closes), axis=0)


def volatility_trend_weights(closes):
    trend = (closes > closes.rolling(50).mean()).astype(float)
    return (trend * _calm(closes)).mul(_share(closes), axis=0)


def ensemble_weights(closes):
    votes = sum(_breakout(closes, n, n // 2) for n in (10, 20, 40, 80)) / 4
    return (votes * _calm(closes)).mul(_share(closes), axis=0)


def momentum_weights(closes, top=3, window=30):
    """Her pazartesi, son 30 günde en çok yükselen 3 coine eşit dağıtır."""
    past = closes / closes.shift(window) - 1
    chosen = (past.rank(axis=1, ascending=False, method="first") <= top) & (past > 0)
    weekly = chosen / top
    weekly[closes.index.day_of_week != 0] = np.nan
    weekly = weekly.ffill().fillna(0)
    return weekly.where(closes.notna(), 0.0).mul(btc_uptrend(closes), axis=0)
