"""Offline benchmark timing and daylight saving coverage."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from tools.winter_reference import offsets, windows

TZ = ZoneInfo("Europe/Helsinki")


@pytest.mark.parametrize("date,n", [("2026-03-29", 92), ("2026-12-01", 96), ("2026-10-25", 100)])
def test_complete_finnish_days_only(date, n):
    day = datetime.fromisoformat(date).replace(tzinfo=TZ)
    prices = {
        t: 4.0 for t in range(int(day.timestamp()), int((day + timedelta(days=1)).timestamp()), 900)
    }
    assert len(prices) == n
    prices[max(prices)] = -100.0
    o = offsets(prices, TZ)
    assert list(o.values()).count(1.5) == list(o.values()).count(-1.0) == 16
    assert o[max(o)] != 1.5
    prices.pop(min(prices))
    assert offsets(prices, TZ) == {}


def test_quarter_starts_and_tie_breaks():
    v = [8] * 96
    v[1:17] = [0] * 16
    v[71:87] = [50] * 16
    assert windows(tuple(v)) == (1, 5, 9, 13, 71, 75, 79, 83)
    assert windows((2,) * 96) == tuple(range(0, 32, 4))
