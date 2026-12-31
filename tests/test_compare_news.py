import pandas as pd

from compare_news import news_strategies


def test_news_rules_only_trade_when_the_score_allows():
    days = pd.date_range("2024-01-01", periods=150, tz="UTC")
    closes = pd.DataFrame({"BTCUSDT": range(1, 151), "ETHUSDT": range(1, 151)}, index=days, dtype=float)
    score = pd.Series(0.5, index=days)
    score.iloc[-2] = -0.5
    score.iloc[-1] = -2
    s = news_strategies(closes, score)
    assert s["Haber freni"].sum(axis=1).tail(3).round(6).tolist() == [1, 1, 0]
    assert s["Haber filtresi"].sum(axis=1).tail(3).round(6).tolist() == [1, 0, 0]
    assert s["Yalnızca haber"]["BTCUSDT"].tail(3).tolist() == [1, 0, 0]
    assert (s["Yalnızca haber"]["ETHUSDT"] == 0).all()
