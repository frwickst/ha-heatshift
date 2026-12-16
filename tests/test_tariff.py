"""Check information boundaries, economic dispatch and a read-only HA preview."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift.planner import ACTIVE, Policy, Slot
from custom_components.heatshift.tariff import (
    Response,
    choose,
    identify_response,
    opportunity,
    published,
    solve,
)
from custom_components.heatshift.thermal import State
from tools.winter import TZ, price_stops

from .lab import lab
from .test_lab import configure, fake_device, sensors, stamps, synthetic


def test_price_publication():
    start = int(datetime(2026, 1, 1, tzinfo=TZ).timestamp())
    slots = [Slot(start + 900 * i, 1, 0, i // 4 % 24) for i in range(192)]
    assert price_stops(slots)[56:58] == [96, 192]
    assert price_stops(slots, 840)[55:57] == [96, 192]
    assert price_stops(slots, publications={})[95] == 96
    assert price_stops(slots, publications={"2026-01-02": slots[57].ts + 1})[57:59] == [96, 192]


@pytest.mark.parametrize("month,day,length", [(3, 28, 92), (10, 24, 100)])
def test_complete_tomorrow_only(month, day, length):
    now = datetime(2026, month, day, tzinfo=TZ)
    midnight = int((now + timedelta(days=1)).timestamp())
    quotes = {midnight + 900 * i: 1 for i in range(-96, length + 4)}
    assert len(published(quotes, midnight - 3600, TZ)) == 96 + length
    del quotes[midnight + 900]
    assert len(published(quotes, midnight - 3600, TZ)) == 96


def test_cost_not_energy():
    r = Response(0.32, 0.23, 0.4)
    p = Policy(20, 21, 22.5)
    s = State(21, None)

    def first(prices, hour=10):
        slots = [Slot(i * 900, v, 0, hour) for i, v in enumerate(prices)]
        return choose(solve(r, slots, p)[0], s, p, slots[0])

    assert first([-5] * 8) > 21
    assert first([1] + [45] * 8) > 21
    assert first([45] + [1] * 8) < 21
    assert first([-5] * 8, 23) <= 21
    assert first([0] * 8) == 21
    assert opportunity([1, 50], r)[0] > opportunity([1, 1], r)[0]
    assert first([10] * 12) <= 21


def test_response_has_evidence():
    data = synthetic(0)
    assert identify_response(data, 1, 0.95, False)
    assert not identify_response(data[:50], 1, 0.95, False)
    assert not identify_response(data, 0, 0.95, False)
    assert not identify_response(data, 1, 1, True)
    assert identify_response([replace(s, watts=s.demand * 1000) for s in data], 1, 1, True)


async def test_tariff_profile_is_disarmed_and_uses_actual_quotes():
    assert "tariff" not in ACTIVE
    async with lab(recorder=True) as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now, i=4)
        writes = fake_device(hass)
        entry = await configure(hass, i=4)
        z = entry.runtime_data
        await z.work(z.db.append, synthetic(now), now)
        z.calibration = dict(
            watts=1300, scale=1.2, meter="sensor.phase", hits=36, tested=40, shifted=3, period=600
        )
        today = datetime.fromtimestamp(now, z.tz).replace(hour=0, minute=0, second=0, microsecond=0)
        end = int((today + timedelta(days=2)).timestamp())
        start = int(today.timestamp())
        q = (end - start) // 900
        hass.states.async_set(
            "sensor.prices",
            4,
            {"unit_of_measurement": "c/kWh", "raw_today": stamps(start, [4, 1, 40, 9] * (q // 4))},
        )
        await z.change(mode="tariff", retrain=True)
        assert z.data.get("published_quarters") == min(192, (end - now) // 900), z.data.get("status")
        assert len(z.data["schedule"]) == min(192, (end - now) // 900)
        assert z.data["vs_static"] == pytest.approx(z.data["static_cost"] - z.data["cost"])
        assert z.data["static_cost"] == pytest.approx(z.data["baseline_cost"])
        with pytest.raises(ValueError):
            await z.change(arm=True)
        assert not z.armed and not writes
