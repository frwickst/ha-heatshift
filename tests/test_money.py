"""Calibration, accounting, sidebar permissions and non-actuating edits."""

import asyncio
from types import SimpleNamespace

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift.calibration import from_recorder, identify
from custom_components.heatshift.energy import interval, rating, summary
from custom_components.heatshift.panel import overview, tune
from custom_components.heatshift.planner import Policy
from custom_components.heatshift.thermal import Sample

from .lab import lab
from .test_lab import configure, fake_device, sensors, stamps, synthetic


def test_pulse_attribution():
    demand = []
    power = []
    for j in range(300):
        start = j * 600
        pct = 3 + ((j * 37 + j // 7) % 31)
        demand.append((start, pct))
        duration = pct * 15
        power.extend(
            [(start - 10, 230), (start, 830), (start + duration - 10, 830), (start + duration, 230)]
        )
    result = identify(demand, {"phase": power})
    assert result["watts"] == 600 and result["scale"] == 2.5
    assert result["hits"] == result["tested"]
    assert not identify(demand[:100], {"phase": power[:400]})
    assert not identify([(t, 10) for t, _ in demand], {"phase": power})
    assert not identify(demand, {"phase": power, "other": [(t, w * 2) for t, w in power]})
    assert not identify(demand[:200] + [(t, 15) for t, _ in demand[200:]], {"phase": power})


def test_signed_cost_and_gaps():
    p = Policy(21, 22, 23)
    sample = Sample(0, 20, 22, 0, demand=0.20, price=-10)
    r = rating({"kind": "floor", "demand": "sensor.pi"}, {"watts": 1200, "scale": 2.5})
    point = interval(sample, r, p)
    assert point["cost"] == pytest.approx(-0.005)
    assert point["outside"] == 5
    assert summary([point], 0, 600)["coverage"] == 50
    assert interval(sample, rating({"demand": "s"}, None), p)["cost"] is None
    assert (
        interval(
            sample, rating({"kind": "heat_pump", "demand": "s"}, {"watts": 100, "scale": 1}), p
        )["cost"]
        is None
    )
    assert summary([], 0, 900)["cost"] is None


async def call(hass, handler, admin=True, **msg):
    result = asyncio.get_running_loop().create_future()
    conn = SimpleNamespace(
        user=SimpleNamespace(is_admin=admin),
        send_error=lambda ident, code, reason: result.set_result({"error": code}),
        send_result=lambda ident, data: result.set_result(data),
    )
    handler(hass, conn, {"id": 1, **msg})
    return await asyncio.wait_for(result, 10)


async def test_panel_and_tuning():
    async with lab(recorder=True) as hass:
        from homeassistant.components.recorder import get_instance

        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        writes = fake_device(hass)
        entry = await configure(hass, control=False)
        z = entry.runtime_data
        recorder = get_instance(hass)
        assert not await recorder.async_add_executor_job(
            from_recorder, hass, {**z.cfg, "phases": ["sensor.total"]}, now
        )
        await z.work(z.db.append, synthetic(now), now)
        z.calibration = dict(
            watts=1300, scale=1.2, meter="sensor.phase", hits=36, tested=40, shifted=3, period=600
        )
        await z.change(retrain=True)
        assert z.data["cost"] == pytest.approx(sum(p["cost"] for p in z.data["schedule"]))
        assert z.data["savings"] == pytest.approx(z.data["baseline_cost"] - z.data["cost"])
        midnight = int(
            dt_util.utc_from_timestamp(now)
            .astimezone(z.tz)
            .replace(hour=0, minute=0, second=0, microsecond=0)
            .timestamp()
        )
        hass.states.async_set(
            "sensor.prices",
            4,
            {"unit_of_measurement": "c/kWh", "raw_today": stamps(midnight, [1, 5, 12, 8] * 78)},
        )
        await z.tick(dt_util.utc_from_timestamp(now), force=True)
        assert z.data["vs_static"] == pytest.approx(z.data["static_cost"] - z.data["cost"])
        assert z.data["static_cost"] == pytest.approx(z.data["baseline_cost"])
        assert len(z.data["schedule"]) == 192
        assert all(
            "static_cost" in r and "timed_target" not in r and "timed_cost" not in r
            for r in z.data["schedule"]
        )
        from .test_lab import entity

        assert hass.states.get(entity(hass, "sensor", "Forecast static cost")).state != "unknown"
        assert not writes
        from homeassistant.exceptions import Unauthorized

        with pytest.raises(Unauthorized):
            await call(hass, overview, False, days=1)
        result = await call(hass, overview, days=1)
        assert len(result["history"]["points"]) == 96
        assert result["selected"] == entry.entry_id
        prior = result["zones"][0]["settings"]

        async def edit(**kwargs):
            return await call(
                hass, tune, original=prior, zone=entry.entry_id, settings={**prior, **kwargs}
            )

        assert "error" in await edit(base=40)
        assert "error" in await edit(allow_control=True)
        assert await edit(spread=7) is True
        assert "error" in await edit(spread=8)
        assert entry.options["spread"] == 7 and not writes
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(hass)
        old = registry.async_get_or_create(
            "sensor", "heatshift", entry.entry_id + "_timed_cost", config_entry=entry
        )
        keep = registry.async_get_or_create(
            "sensor", "heatshift", entry.entry_id + "_unrelated", config_entry=entry
        )
        await hass.config_entries.async_reload(entry.entry_id)
        assert registry.async_get(old.entity_id) is None
        assert registry.async_get(keep.entity_id) is not None
        assert entry.runtime_data.cfg["spread"] == 7 and not entry.runtime_data.armed and not writes
