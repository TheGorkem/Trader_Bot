"""Forex ve ABD hisseleri için günlük portföy stratejileri ve maliyetli sınama.

Tablolarda satırlar işlem günü, sütunlar semboldür. Ağırlık +1 tüm sermayeyle alış,
-1 tüm sermayeyle açığa satıştır. Mutlak ağırlıkların toplamı 1'i geçmez (kaldıraç yok).
Kurallar ve ayarlar kripto turundakiyle aynıdır; yalnızca oynaklık hedefi piyasaya göre ölçeklendi.
"""
import numpy as np
import pandas as pd

YEAR = 252


def run(opens, closes, targets, cost, carry=None, markup=0.0):
    """Kapanışta belirlenen ağırlıklara ertesi işlem gününün açılışında geçer.

    Getiri açılıştan açılışa ölçülür, yani gece ve hafta sonu boşlukları dahildir.
    carry: alış pozisyonunun yıllık taşıma getirisi. markup: her iki yönde aracı kurum payı.
    Taşıma takvim günüyle işler, bu yüzden cuma pozisyonu üç gün öder.
    """
    held = targets.shift(1).where(opens.notna()).fillna(0).to_numpy()
    exits = opens.shift(-1).fillna(closes)
    moves = (exits / opens - 1).fillna(0).to_numpy()
    days = np.append(np.diff(opens.index.to_numpy()) / np.timedelta64(1, "D"), 1.0) / 365
    rates = np.zeros_like(moves) if carry is None else carry.loc[opens.index, opens.columns].to_numpy()

    weights = np.zeros(held.shape[1])
    returns, turnover = [], 0.0
    for target, move, rate, span in zip(held, moves, rates, days):
        traded = np.abs(target - weights).sum()
        gain = target @ move + (target @ rate - markup * np.abs(target).sum()) * span
        weights = target * (1 + move) / (1 + gain)
        returns.append((1 - cost * traded) * (1 + gain) - 1)
        turnover += traded
    returns[-1] = (1 + returns[-1]) * (1 - cost * np.abs(weights).sum()) - 1
    return pd.Series(returns, index=opens.index), turnover + np.abs(weights).sum()


def _breakout(closes, entry, exit_, short):
    """Giriş kanalı aşılınca pozisyon açar, ters yöndeki kısa kanal aşılınca kapatır."""
    def side(up_in, down_out):
        state = pd.DataFrame(np.nan, index=closes.index, columns=closes.columns)
        return state.mask(down_out, 0.0).mask(up_in, 1.0).ffill().fillna(0)

    longs = side(closes > closes.rolling(entry).max().shift(),
                 closes < closes.rolling(exit_).min().shift())
    if not short:
        return longs
    return longs - side(closes < closes.rolling(entry).min().shift(),
                        closes > closes.rolling(exit_).max().shift())


def _direction(signal, short):
    return np.sign(signal).fillna(0).clip(lower=-1 if short else 0)


def _calm(closes, target, window=30):
    volatility = closes.pct_change(fill_method=None).rolling(window).std() * YEAR ** 0.5
    return (target / volatility).clip(upper=1).fillna(0)


def _regime(closes, market, short, window=100):
    """Hissede SPY 100 günlük ortalamanın üstündeyken alış; forex'te paritenin kendi yönü."""
    if short:
        return _direction(closes - closes.rolling(window).mean(), True)
    up = (market > market.rolling(window).mean()).astype(float)
    return pd.DataFrame({c: up for c in closes}, index=closes.index)


def bot_signal(closes, market, short, target):
    """Botun bugünkü kuralı (5/20 ortalama), günlük mumda."""
    return _direction(closes.rolling(5).mean() - closes.rolling(20).mean(), short) / closes.shape[1]


def filtered_breakout(closes, market, short, target):
    state, regime = _breakout(closes, 20, 10, short), _regime(closes, market, short)
    return state.where(state == regime, 0.0) / closes.shape[1]


def volatility_trend(closes, market, short, target):
    trend = _direction(closes - closes.rolling(50).mean(), short)
    return trend * _calm(closes, target) / closes.shape[1]


def ensemble(closes, market, short, target):
    votes = sum(_breakout(closes, n, n // 2, short) for n in (10, 20, 40, 80)) / 4
    return votes * _calm(closes, target) / closes.shape[1]


def momentum(closes, market, short, target, top=3, window=30):
    """Her haftanın ilk işlem gününde son 30 günün en güçlü 3 hareketine eşit dağıtır."""
    past = closes / closes.shift(window) - 1
    strength = past.abs() if short else past.where(past > 0)
    chosen = (strength.rank(axis=1, ascending=False, method="first") <= top) * np.sign(past.fillna(0))
    week = pd.Series(closes.index.to_period("W"), index=closes.index)
    weekly = (chosen / top).where(week != week.shift()).ffill().fillna(0)
    regime = _regime(closes, market, short)
    return weekly if short else weekly * regime


STRATEGIES = {
    "Botun kuralı (5/20)": bot_signal,
    "Kırılım + yön filtresi": filtered_breakout,
    "Oynaklık ayarlı trend": volatility_trend,
    "Kırılım topluluğu": ensemble,
    "En güçlü 3": momentum,
}
