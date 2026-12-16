"""Savings profile scenarios. Synthetic prices and thermal response, no hardware."""

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift.energy import projection
from custom_components.heatshift.panel import overview, tune
from custom_components.heatshift.planner import Policy, Slot, make_slots, plan
from custom_components.heatshift.savings import readiness, review_required
from custom_components.heatshift.thermal import Model, State

from .lab import lab
from .test_lab import configure, fake_device, sensors
from .test_money import call

MODEL = Model((-0.04, 0.23, 0.10, 0.18, 0, 0), None, (0.26, 0.32, 0.25, 0), "meter", 400, kw=2)
ZONE = Policy(17, 21, 24, minimum=4)
START = State(21, None)


def horizon(prices):
    return [Slot(i * 900, v, -2, i // 4) for i, v in enumerate(prices)]


def test_preheat_and_recovery():
    slots = horizon([1] * 36 + [20] * 16 + [5] * 24)
    d = plan(MODEL, START, slots, ZONE, "savings")
    assert max(d.path[:36]) == 24 and min(d.path[36:52]) < 21
    assert min(s.probe for s in d.states) >= 20
    assert not review_required(ZONE, START, d)
    assert d.tier == "normal"
    result = projection(MODEL, START, slots, d, ZONE, "savings")
    assert result["net"] == pytest.approx(
        result["baseline_cost"] - result["cost"] - result["recovery"]
    )
    assert 0 < result["net"] <= result["savings"]
    assert result["charging"] > 0
    assert result["warmest"] <= 24
    assert all(r["room_min"] == 20 for r in result["schedule"])


def test_separate_room_air_and_floor_limits():
    pol = replace(ZONE, kind="floor", low=23, base=24, high=26, air_low=19, air_high=23)
    m = replace(MODEL, room=(0, 0.03, 0.01, 0.2, 0))
    assert readiness(pol, m, State(24, None)) == "savings needs room air"
    assert readiness(pol, replace(m, kw=0), State(24, 21)) == "savings needs calibrated power"
    d = plan(m, State(24, 21), horizon([1] * 12 + [50] * 16 + [5] * 16), pol, "savings")
    assert min(d.path) >= 23 and max(d.path) <= 26
    assert min(d.floors) >= 19 and max(d.ceilings) <= 23
    assert review_required(pol, State(24, 17.8), d)


@pytest.mark.parametrize("price,tier", [(40, "mild"), (80, "deep")])
def test_cool_only_for_incremental_euros(price, tier):
    m = replace(MODEL, kw=4)
    p = replace(ZONE, minimum=2)
    slots = horizon([5] * 8 + [price] * 28 + [5] * 20)
    d = plan(m, START, slots, p, "savings")
    assert d.tier == tier and d.incremental >= (0.50 if tier == "deep" else 0.10)
    assert min(s.probe for s in d.states) >= (18 if tier == "deep" else 19)
    assert d.floors[-1] == 20 and d.floors[0] == 20
    assert all(t >= 20 for t in d.path[36:])
    assert plan(m, START, slots, replace(p, mild_eur=99, deep_eur=99), "savings").tier == "normal"
    assert (
        plan(m, START, [replace(s, day_average=price - 2) for s in slots], p, "savings").tier
        == "normal"
    )


def test_flat_prices_and_late_boost():
    flat = plan(MODEL, START, horizon([10] * 96), ZONE, "savings")
    assert set(flat.path) == {21}
    slots = horizon([-10] * 12 + [50] * 8 + [3] * 32)
    slots[:4] = [replace(x, hour=23) for x in slots[:4]]
    d = plan(MODEL, START, slots, ZONE, "savings", previous=24, hold=4)
    assert max(d.path[:4]) <= 21
    assert max(d.path) <= 24
    assert not replace(ZONE, deep_min=16).valid()
    assert not replace(ZONE, deep_eur=0.01).valid()


def test_daily_average_by_helsinki_date():
    tz = ZoneInfo("Europe/Helsinki")
    start = int(datetime(2026, 12, 16, 0, 0, tzinfo=tz).timestamp())
    slots = make_slots(
        start - 900, {start - 1800: 1, start - 900: 3, start: 10, start + 900: 20}, 0, tz
    )
    assert [s.day_average for s in slots] == [2, 15, 15]


async def test_quick_edit_persists_without_writes():
    async with lab() as hass:
        sensors(hass, int(dt_util.utcnow().timestamp()) // 900 * 900, 4)
        writes = fake_device(hass)
        entry = await configure(hass, i=4, control=False)
        z = entry.runtime_data
        old = (await call(hass, overview, days=1))["zones"][0]["settings"]

        async def edit(**changes):
            return await call(
                hass,
                tune,
                original=old,
                settings={**old, **changes},
                zone=entry.entry_id,
                savings=True,
                original_mode="learning",
            )

        assert "error" in await edit(deep_min=19.5)
        assert "error" in await edit(mild_eur=0.60)
        assert await edit(low=17, base=21, high=24, deep_min=17, mild_eur=0.15) is True
        assert z.mode == "savings" and z.cfg["mild_eur"] == 0.15
        await hass.config_entries.async_reload(entry.entry_id)
        assert entry.runtime_data.mode == "savings"
        assert entry.runtime_data.cfg["deep_min"] == 17
        assert not entry.runtime_data.armed and not writes
