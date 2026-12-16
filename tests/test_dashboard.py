"""Read-only dashboard projections and inheritance through real HA entries."""

from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift.dashboard import boundaries, load_profile, price_days
from custom_components.heatshift.house import House, house
from custom_components.heatshift.panel import overview, set_defaults, tune
from custom_components.heatshift.runtime import master

from .lab import lab
from .test_lab import configure, fake_device, sensors, stamps, synthetic
from .test_money import call

TZ = ZoneInfo("Europe/Helsinki")


@pytest.mark.parametrize("date,hours", [("2026-03-29", 23), ("2026-10-25", 25), ("2026-12-16", 24)])
def test_calendar_day_and_quarter_windows(date, hours):
    now = int(datetime.fromisoformat(date + "T12:05").replace(tzinfo=TZ).timestamp())
    start, end, stop = boundaries(now, TZ)
    assert end - start == hours * 3600
    quotes = {ts: 5 for ts in range(start, stop, 900)}
    for t in range(start + 900, start + 900 + 4 * 3600, 900):
        quotes[t] = -3
    quotes.pop(stop - 900)
    today, tomorrow = price_days(quotes, now, TZ)
    assert len(today) == hours * 4
    assert today[1] == {"at": start + 900, "price": -3}
    assert tomorrow[-1] == {"at": stop - 900, "price": None}
    power = {t: 1000 if t < start else 2000 for t in range(start - 7 * 86400, now, 300)}
    result = load_profile(power, now, TZ, quotes)
    elapsed = (now - start) / 3600
    assert result["used"] == pytest.approx(2 * elapsed)
    assert result["projected"] == pytest.approx(hours + elapsed)
    assert result["projected_cost"] == pytest.approx((hours + elapsed) * 0.05 - 0.08 * 8)
    assert result["missing_minutes"] == 0
    assert len(result["hours"]) == hours
    tomorrow = result["tomorrow"]
    assert tomorrow["used"] is None
    assert tomorrow["projected"] == pytest.approx((stop - end) / 3600)
    assert tomorrow["projected_cost"] is None
    quotes[stop - 900] = 5
    power[end] = 50000  # a future reading must never enter the estimate
    quoted = load_profile(power, now, TZ, quotes)["tomorrow"]
    assert quoted["projected_cost"] == pytest.approx(tomorrow["projected"] * 0.05)
    assert quoted["measured_minutes"] == 0
    assert load_profile({}, now, TZ)["projected"] is None
    del power[start + 300]
    filled = load_profile(power, now, TZ)
    assert filled["gap_minutes"] == 5
    assert filled["used"] == pytest.approx(result["used"] - 2 / 12)
    assert filled["projected"] == pytest.approx(result["projected"] - 1 / 12)


async def test_off_dashboard_does_not_activate_train_or_write_zone():
    async with lab(recorder=True) as hass:
        now = int(dt_util.utcnow().timestamp()) // 300 * 300
        start, _, stop = boundaries(now, TZ)
        sensors(hass, now)
        writes = fake_device(hass)
        hass.states.async_set("sensor.house_meter_active_power", 1400, {"unit_of_measurement": "W"})
        hass.states.async_set(
            "sensor.prices",
            5,
            {
                "unit_of_measurement": "c/kWh",
                "raw_today": stamps(start, [1, 5, 12, 8] * ((stop - start) // 3600)),
            },
        )
        entry = await configure(hass, master_on=False, control=False)
        z = entry.runtime_data
        with (
            patch(
                "custom_components.heatshift.dashboard.backfill",
                return_value=synthetic(now // 900 * 900),
            ),
            patch(
                "custom_components.heatshift.dashboard.power_means",
                return_value={ts: 1500 for ts in range(start - 2 * 86400, now, 300)},
            ),
        ):
            result = await call(hass, overview, days=1)
        assert not result["enabled"] and not master(hass).enabled and not z.armed
        assert result["zones"][0]["data"] == {"status": "disabled"}
        assert result["preview"].get("schedule"), result["preview"]
        assert result["prices"][0][0]["price"] is not None
        assert len(result["preview"]["schedule"]) == min(192, (stop - now // 900 * 900) // 900)
        assert result["electricity"]["projected"] == pytest.approx(36)
        assert result["history"]["totals"]["observed"] > 0
        assert z.model is None and not writes and not await z.work(z.db.samples, now)


async def test_settings_inherit_per_field_preserve_limits_and_reset():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 300 * 300
        writes = fake_device(hass)
        entries = []
        for i in range(2):
            sensors(hass, now, i)
            entries.append(await configure(hass, i, master_on=False, control=False))
        h = house(hass)
        old = h.defaults.copy()
        changed = dict(old, ideal=21.4, deep_min=17.5, mild_eur=0.15, no_late_boost=False, fee=1)
        result = await call(hass, overview, days=1)
        zone = result["zones"][0]
        custom = {**zone["settings"], "ideal": 20.5}
        assert (
            await call(hass, tune, original=zone["settings"], zone=zone["id"], settings=custom)
            is True
        )
        assert "error" in await call(
            hass, set_defaults, original=old, settings=dict(changed, deep_min=20)
        )
        assert await call(hass, set_defaults, original=old, settings=changed) is True
        assert "error" in await call(hass, set_defaults, original=old, settings=old)
        loaded = House(hass)
        await loaded.load()
        assert loaded.defaults == changed and loaded.values == h.values
        assert entries[0].runtime_data.cfg["ideal"] == 20.5
        assert entries[1].runtime_data.cfg["ideal"] == 21.4
        sensors(hass, now, 2)
        entries.append(await configure(hass, 2, master_on=False, control=False))
        for entry in entries:
            cfg = entry.runtime_data.cfg
            assert cfg["base"] == 23.5 and cfg["low"] == 21 and cfg["high"] == 25
            assert cfg["deep_min"] == 17.5 and cfg["fee"] == 1 and not cfg["no_late_boost"]
        current = (await call(hass, overview, days=1))["zones"][0]
        assert current["overrides"] == ["ideal"]
        assert (
            await call(
                hass,
                tune,
                original=current["settings"],
                zone=current["id"],
                settings={**current["settings"], **changed},
            )
            is True
        )
        await h.set_defaults(old, changed)
        assert all(e.runtime_data.cfg["ideal"] == 21 for e in entries)
        assert not master(hass).enabled and not writes


def test_forecast_stops_at_first_price_gap_or_48_hours():
    from custom_components.heatshift.planner import make_slots

    quotes = {i * 900: 0.0 for i in range(220)}
    assert len(make_slots(0, quotes, 5, TZ)) == 192
    quotes[121 * 900] = None
    assert len(make_slots(0, quotes, 5, TZ)) == 121
    del quotes[121 * 900]
    assert len(make_slots(0, quotes, 5, TZ)) == 121
