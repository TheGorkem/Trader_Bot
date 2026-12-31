import numpy as np
import pandas as pd
import pytest

from portfolio import (
    btc_uptrend, ensemble_weights, filtered_breakout_weights, momentum_weights,
    run_portfolio, volatility_trend_weights,
)

NAN = float("nan")


def table(**columns):
    n = len(next(iter(columns.values())))
    return pd.DataFrame(columns, index=pd.date_range("2024-01-01", periods=n, tz="UTC"), dtype=float)


def test_target_is_traded_at_the_next_open():
    opens, closes = table(A=[100, 200, 220]), table(A=[200, 220, 220])
    returns, _ = run_portfolio(opens, closes, table(A=[1, 1, 1]), cost=0)
    assert (1 + returns).prod() == pytest.approx(1.10)


def test_cost_is_charged_on_what_is_traded():
    flat = table(A=[100] * 4)
    returns, turnover = run_portfolio(flat, flat, table(A=[0.5, 0, 0, 0]), cost=0.01)
    assert turnover == pytest.approx(1.0)
    assert (1 + returns).prod() == pytest.approx(0.995 ** 2)


def test_two_coins_share_the_money():
    opens = table(A=[100, 100, 200], B=[100, 100, 100])
    returns, _ = run_portfolio(opens, opens, table(A=[.5] * 3, B=[.5] * 3), cost=0)
    assert (1 + returns).prod() == pytest.approx(1.5)


def test_delisted_coin_is_sold_at_its_last_close():
    opens, closes = table(A=[100, 100, NAN, NAN]), table(A=[100, 50, NAN, NAN])
    returns, _ = run_portfolio(opens, closes, table(A=[1, 1, 1, 1]), cost=0)
    assert (1 + returns).prod() == pytest.approx(0.5)


def random_prices(n=400):
    rng = np.random.default_rng(1)
    steps = rng.normal(0.001, 0.04, (n, 4)).cumsum(axis=0)
    prices = table(**{c: 100 * np.exp(steps[:, i])
                      for i, c in enumerate(["BTCUSDT", "B", "C", "D"])})
    prices.loc[prices.index[:150], "D"] = NAN
    return prices


ALL = [filtered_breakout_weights, volatility_trend_weights, ensemble_weights, momentum_weights]


@pytest.mark.parametrize("weights", ALL)
def test_weights_never_use_borrowed_money(weights):
    result = weights(random_prices())
    assert (result >= 0).all().all()
    assert result.sum(axis=1).max() <= 1 + 1e-9
    assert result.sum(axis=1).max() > 0


@pytest.mark.parametrize("weights", ALL)
def test_weights_do_not_change_when_future_days_are_added(weights):
    prices = random_prices()
    full = weights(prices)
    for end in (230, 301, 377):
        pd.testing.assert_frame_equal(weights(prices[:end]), full[:end], check_freq=False)


@pytest.mark.parametrize("weights", ALL)
def test_unlisted_coin_gets_nothing(weights):
    assert (weights(random_prices())["D"][:150] == 0).all()


def test_btc_filter_is_off_until_btc_is_above_its_average():
    rising = table(BTCUSDT=range(1, 121))
    assert not btc_uptrend(rising).iloc[98]
    assert btc_uptrend(rising).iloc[99]
    assert not btc_uptrend(rising[::-1].set_axis(rising.index)).any()
