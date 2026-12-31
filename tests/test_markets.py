import numpy as np
import pandas as pd
import pytest

from compare_markets import repair_event, splice
from markets import STRATEGIES, run


def table(start="2024-01-01", **columns):
    n = len(next(iter(columns.values())))
    return pd.DataFrame(columns, index=pd.bdate_range(start, periods=n), dtype=float)


def test_short_gains_when_price_falls():
    opens = table(A=[100, 100, 90])
    returns, _ = run(opens, opens, table(A=[-1, -1, -1]), cost=0)
    assert (1 + returns).prod() == pytest.approx(1.10)


def test_short_pays_cost_on_entry_and_exit():
    flat = table(A=[100] * 4)
    returns, turnover = run(flat, flat, table(A=[-1] * 4), cost=0.01)
    assert turnover == pytest.approx(2.0)
    assert (1 + returns).prod() == pytest.approx(0.99 ** 2)


def test_weekend_carry_is_three_days_and_markup_hits_both_sides():
    flat = table("2024-01-04", A=[100] * 3)  # perşembe, cuma, pazartesi
    carry = flat * 0 + 0.0365
    long, _ = run(flat, flat, table("2024-01-04", A=[1] * 3), 0, carry, markup=0.00365)
    short, _ = run(flat, flat, table("2024-01-04", A=[-1] * 3), 0, carry, markup=0.00365)
    assert long.iloc[1] == pytest.approx(3 * (0.0001 - 0.00001))
    assert short.iloc[1] == pytest.approx(3 * (-0.0001 - 0.00001))


def test_weekend_gap_hits_the_position():
    opens, closes = table("2024-01-04", A=[100, 100, 80]), table("2024-01-04", A=[100, 100, 80])
    returns, _ = run(opens, closes, table("2024-01-04", A=[1] * 3), cost=0)
    assert returns.iloc[1] == pytest.approx(-0.20)


def random_prices(n=400):
    steps = np.random.default_rng(1).normal(0.0005, 0.01, (n, 5)).cumsum(axis=0)
    return table(**{c: 100 * np.exp(steps[:, i]) for i, c in enumerate("ABCDE")})


@pytest.mark.parametrize("short", [True, False])
@pytest.mark.parametrize("name", STRATEGIES)
def test_no_leverage_no_lookahead(name, short):
    prices = random_prices()
    def weights(p):
        return STRATEGIES[name](p, p["A"], short, 0.10)
    full = weights(prices)
    assert 0 < full.abs().sum(axis=1).max() <= 1 + 1e-9
    assert (full.min().min() < 0) == short
    for end in (230, 301, 377):
        pd.testing.assert_frame_equal(weights(prices[:end]), full[:end], check_freq=False)


def ohlc(opens, closes):
    return table(open=opens, close=closes)


def test_repair_event_replaces_fake_jump_with_market_move():
    market = ohlc([100, 100, 102, 102], [100, 100, 104, 104])
    day = market.index[2]
    fixed = repair_event(ohlc([60, 60, 30, 33], [60, 60, 33, 33]), market, day)
    assert fixed["open"][day] / fixed["close"].iloc[1] == pytest.approx(1.02)
    assert fixed["close"][day] / fixed["open"][day] == pytest.approx(1.10)
    stale = repair_event(ohlc([60, 60, 60, 80], [60, 60, 78, 80]), market, day, stale_open=True)
    assert stale["close"][day] / stale["close"].iloc[1] == pytest.approx(1.04)
    assert stale["open"][day] == pytest.approx(stale["close"].iloc[1])


def test_splice_joins_two_codes_without_a_jump():
    market = ohlc([100, 100, 110, 110], [100, 100, 110, 110])
    old, new = ohlc([10, 10], [10, 10]), ohlc([5, 6, 7, 8], [5, 6, 7, 8]).iloc[3:]
    joined = splice(old, new, market)
    assert len(joined) == 4
    assert joined["open"].iloc[3] == pytest.approx(joined["close"].iloc[2])
    assert joined["close"].iloc[2] / joined["close"].iloc[1] == pytest.approx(1.10)
