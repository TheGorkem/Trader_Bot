import pandas as pd
import pytest

from signals import BUY, SELL, WAIT, moving_average_signal


def candles(closes):
    return pd.DataFrame({"close": [float(c) for c in closes]})


def test_no_signal_when_long_average_cannot_be_compared_yet():
    # Kesişim için uzun ortalamanın son iki mumda da hesaplanması gerekir.
    assert moving_average_signal(candles([10] * 20)) is None


def test_no_signal_for_empty_data():
    assert moving_average_signal(candles([])) is None


def test_buy_when_short_average_crosses_above_long():
    result = moving_average_signal(candles([100] * 10 + [90] * 14 + [200]))
    assert result.action == BUY


def test_sell_when_short_average_crosses_below_long():
    result = moving_average_signal(candles([100] * 10 + [110] * 14 + [10]))
    assert result.action == SELL


def test_wait_when_uptrend_is_already_running():
    result = moving_average_signal(candles(range(1, 41)))
    assert result.action == WAIT
    assert result.trend == "up"


def test_wait_when_downtrend_is_already_running():
    result = moving_average_signal(candles(range(41, 1, -1)))
    assert result.action == WAIT
    assert result.trend == "down"


def test_wait_when_averages_are_equal():
    result = moving_average_signal(candles([10] * 30))
    assert result.action == WAIT
    assert result.trend == "flat"


def test_reports_the_values_the_signal_is_based_on():
    result = moving_average_signal(candles(range(1, 41)))
    assert result.close == 40
    assert result.short_average == pytest.approx(38)
    assert result.long_average == pytest.approx(30.5)


def test_rounding_noise_in_a_flat_market_is_not_a_crossing():
    for start in (0.3, 0.7, 98765.43, 1234.56):
        for flat in (0.1, 0.123, 0.0000123):
            result = moving_average_signal(candles([start] * 7 + [flat] * 60))
            assert (result.action, result.trend) == (WAIT, "flat")
