import pandas as pd
import pytest

from backtest import breakout_positions, run_backtest, sma_positions


def frame(opens, closes=None):
    closes = opens if closes is None else closes
    return pd.DataFrame({
        "open_time": pd.date_range("2024-01-01", periods=len(opens), freq="D", tz="UTC"),
        "open": [float(x) for x in opens],
        "high": [float(max(a, b)) for a, b in zip(opens, closes)],
        "low": [float(min(a, b)) for a, b in zip(opens, closes)],
        "close": [float(x) for x in closes],
    })


def test_signal_is_traded_at_the_next_open_not_the_same_candle():
    # Sinyal 0. mumun kapanışında gelir; o mumdaki sıçrama kazanca yazılamaz.
    data = frame([100, 200, 220], [200, 220, 220])
    result = run_backtest(data, pd.Series([1, 1, 1]), cost=0)
    assert result.total_return == pytest.approx(0.10)


def test_always_out_earns_nothing():
    result = run_backtest(frame([100, 200, 300]), pd.Series([0, 0, 0]), cost=0.01)
    assert result.total_return == 0
    assert result.trades == 0


def test_cost_is_paid_on_entry_and_exit():
    result = run_backtest(frame([100] * 4), pd.Series([1, 0, 0, 0]), cost=0.01)
    assert result.total_return == pytest.approx(0.99 * 0.99 - 1)
    assert result.trades == 1


def test_open_position_is_closed_with_cost_at_the_end():
    result = run_backtest(frame([100] * 4), pd.Series([1, 1, 1, 1]), cost=0.01)
    assert result.total_return == pytest.approx(0.99 * 0.99 - 1)


def test_max_drawdown():
    data = frame([100, 100, 200, 100, 150])
    result = run_backtest(data, pd.Series([1] * 5), cost=0)
    assert result.max_drawdown == pytest.approx(-0.5)


def test_sma_positions_hold_while_short_average_is_above():
    closes = [10, 10, 10, 20, 20, 5, 5]
    assert list(sma_positions(frame(closes), 1, 3)) == [0, 0, 0, 1, 1, 0, 0]


def test_breakout_enters_on_new_high_and_exits_on_new_low():
    closes = [10, 11, 10, 15, 14, 14, 9, 9]
    assert list(breakout_positions(frame(closes), 3, 2)) == [0, 0, 0, 1, 1, 1, 0, 0]


def test_positions_do_not_change_when_future_candles_are_added():
    closes = [10, 12, 9, 15, 14, 18, 7, 9, 22, 21, 5, 6, 30, 28]
    full = frame(closes)
    for positions in (lambda d: sma_positions(d, 2, 4), lambda d: breakout_positions(d, 3, 2)):
        for end in range(5, len(closes)):
            assert list(positions(full[:end])) == list(positions(full))[:end]
