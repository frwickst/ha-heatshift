"""Offline cooling, savings and thermostat ownership checks."""

from dataclasses import replace

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift.coast import assess
from custom_components.heatshift.const import DEFAULTS
from custom_components.heatshift.cooling import Cooling, episodes, prior_duty
from custom_components.heatshift.energy import projection
from custom_components.heatshift.inputs import policy
from custom_components.heatshift.planner import plan
from custom_components.heatshift.thermal import Sample

from .lab import lab
from .test_lab import configure, sensors
from .test_savings import MODEL, START, ZONE, horizon

CURVE = Cooling(
    42, (-0.08, 0.0, 0.0, 0.1, 0.0), (10, 9, 8, 7), (0.1,) * 4, (0.15,) * 4, 1, (18, 24, -15, 6)
)
SLOTS = horizon([80] * 3 + [3] * 20)


def simulate(slots=SLOTS, curve=CURVE, prior=0.2, **options):
    d = plan(MODEL, START, slots, ZONE, "savings")
    return assess(MODEL, START, slots, ZONE, d, curve, prior, {**DEFAULTS, **options})


def test_shift_priced_recovery():
    d, info = simulate()
    assert info["pause_minutes"] == 30
    assert (info["pause_start"], info["resume_at"]) == (900, 2700)
    assert info["shifted_kwh"] == pytest.approx(info["payback_kwh"])
    assert info["pause_gain"] == pytest.approx(info["shifted_kwh"] * 0.77)
    result = projection(MODEL, START, SLOTS, d, ZONE, "savings")
    assert result["net"] == pytest.approx(
        result["baseline_cost"] - result["cost"] - result["recovery"]
    )
    assert result["net"] > 0
    coast = [r for r in result["schedule"] if r["phase"] == "Coast"]
    assert len(coast) == 2 and all(r["energy"] == r["cost"] == 0 for r in coast)
    assert info["off_curve"][0]["probe"] == 20.94
    assert simulate(pause_limit=15)[1]["pause_minutes"] <= 15


@pytest.mark.parametrize(
    "changes",
    [
        dict(pause_limit=0),
        dict(pause_cents=20),
        dict(pause_buffer=1.2),
        dict(preview=False, allow_pause=False),
        dict(capable=False),
        dict(curve=Cooling()),
        dict(prior=None),
        dict(slots=horizon([4] * 20)),
        dict(slots=horizon([-1] * 3 + [-30] * 20)),
        dict(curve=replace(CURVE, bounds=(18, 24, -20, -10))),
        dict(slots=[replace(x, guarded=True) for x in SLOTS]),
        dict(slots=[replace(x, returning=True) for x in SLOTS]),
        dict(slots=[replace(x, returning=i == 3) for i, x in enumerate(SLOTS)]),
        dict(slots=[replace(x, drying=True) for x in SLOTS]),
    ],
)
def test_no_pause(changes):
    d, info = simulate(**changes)
    assert not d.paused and info["pause_minutes"] == 0


def test_cooling_data_requires_continuity_and_idle_meter():
    series = [
        Sample(i * 300, 21, 21, 1, demand=float(i < 3), watts=1000 if i < 3 else 0)
        for i in range(10)
    ]
    assert prior_duty(series, 900, 1000) == 1
    assert prior_duty(series[1:], 900, 1000) is None
    assert len(list(episodes(series, 1000))[0]) == 2
    assert not list(episodes(series[:4] + series[5:], 1000))
    series[4] = replace(series[4], watts=20)
    assert not list(episodes(series, 1000))


async def setup(hass):
    ts = int(dt_util.utcnow().timestamp()) // 900 * 900
    sensors(hass, ts, i=4)
    hass.states.async_set("sensor.pi_4", 50, {"unit_of_measurement": "%"})
    entry = await configure(hass, i=4)
    z = entry.runtime_data
    assert not z.cfg["allow_pause"]
    z.mode = "savings"
    z.armed = True
    z.expected = 23.5
    writes = []

    async def set_mode(call):
        mode = call.data["hvac_mode"]
        assert call.data["entity_id"] == "climate.lab_4"
        writes.append(mode)
        hass.states.async_set("climate.lab_4", mode, dict(z.climate.attributes))
        hass.states.async_set(
            "sensor.pi_4", 0 if mode == "off" else 50, {"unit_of_measurement": "%"}
        )

    hass.services.async_register("climate", "set_hvac_mode", set_mode)
    pol = policy(z.cfg, z.climate)
    data = dict(
        phase="Coast",
        resume_at=ts + 900,
        schedule=[dict(at=ts, phase="Coast", price=2, room_min=21, room_max=24.5)],
    )
    obs, reason = z.pause.observation(ts)
    assert obs, reason
    assert not await z.pause.begin(ts, obs, pol, data)
    assert not writes
    z.cfg["allow_pause"] = True
    assert not await z.pause.begin(ts, obs, pol, {**data, "resume_at": ts + 3600})
    await z.apply(ts, obs, pol, data)
    assert writes == ["off"] and z.pause.record and z.climate.state == "off"
    return ts, z, writes


async def test_stop_resume_cooldown():
    async with lab() as hass:
        ts, z, writes = await setup(hass)
        assert await z.pause.check(ts + 300)
        assert z.data["remaining"] == 10
        assert z.data["pause_check"] == "zero request, watts unverified"
        assert not await z.pause.check(ts + 900)
        assert writes == ["off", "heat"] and z.armed and z.pause.cooldown > ts + 900
        assert not z.pause.record and z.climate.state == "heat"
        assert await z.work(z.db.pause_times, ts + 900) == {ts, ts + 300}


@pytest.mark.parametrize(
    "case", ["demand", "sensor", "manual", "limit", "price", "disarm", "target"]
)
async def test_early_exit(case):
    async with lab() as hass:
        ts, z, writes = await setup(hass)
        if case == "demand":
            hass.states.async_set("sensor.pi_4", 30, {"unit_of_measurement": "%"})
        elif case == "sensor":
            hass.states.async_set("sensor.outside", "unavailable")
        elif case == "manual":
            hass.states.async_set("climate.lab_4", "heat", dict(z.climate.attributes))
        elif case == "limit":
            hass.states.async_set(
                "climate.lab_4", "off", {**z.climate.attributes, "current_temperature": 21.1}
            )
        elif case == "price":
            hass.states.async_set("sensor.prices", "unavailable")
        elif case == "target":
            hass.states.async_set(
                "climate.lab_4", "off", {**z.climate.attributes, "temperature": 22.5}
            )
        else:
            await z.change(arm=False)
        assert not await z.pause.check(ts + 180)
        assert not z.pause.record and not z.armed and z.climate.state == "heat"
        assert writes == (["off"] if case == "manual" else ["off", "heat"])
        if case == "target":
            assert z.climate.attributes["temperature"] == 22.5


async def test_unavailable_resume_retries_and_blocks_unload():
    async with lab() as hass:
        ts, z, writes = await setup(hass)
        attributes = dict(z.climate.attributes)
        hass.states.async_set("climate.lab_4", "unavailable")
        assert not await z.close()
        assert z.pause.record and not z.closed
        hass.states.async_set("climate.lab_4", "off", attributes)
        assert not await z.pause.check(ts + 60)
        assert writes == ["off", "heat"] and not z.pause.record


async def test_restart_recovers_journaled_off():
    async with lab() as hass:
        _, z, writes = await setup(hass)
        z.pause.record = None  # Simulate lost in-memory ownership before a reload.
        assert await hass.config_entries.async_reload(z.entry.entry_id)
        await hass.async_block_till_done()
        resumed = z.entry.runtime_data
        assert writes == ["off", "heat"] and not resumed.armed and not resumed.pause.record


def test_immediate_peak_and_idle_exclusion():
    slots = horizon([80] * 2 + [3] * 20)
    d, info = simulate(slots)
    assert d.paused[0] and info["pause_start"] == 0
    assert simulate(slots, idle_now=True)[1].get("pause_start") != 0
    assert not simulate(slots, preview=False, allow_pause=False)[0].paused
    assert simulate(slots, preview=False, allow_pause=True)[0].paused[0]


async def test_circuit_reading_aborts_pause():
    async with lab() as hass:
        ts, z, writes = await setup(hass)
        z.cfg["meter"] = "sensor.meter"
        hass.states.async_set("sensor.meter", 370, {"unit_of_measurement": "W"})
        assert not await z.pause.check(ts + 120)
        assert not z.armed and writes == ["off", "heat"]


async def test_stale_observation_disarms():
    async with lab() as hass:
        ts, z, writes = await setup(hass)
        hass.states.async_set(
            "sensor.outside", 1.0, {"unit_of_measurement": "°C"}, timestamp=float(ts - 3700)
        )
        assert not await z.pause.check(ts + 60)
        assert writes == ["off", "heat"] and not z.armed


async def test_resume_error_keeps_pending_intent():
    async with lab() as hass:
        ts, z, writes = await setup(hass)

        async def broken(call):
            raise RuntimeError("Simulated unavailable service")

        hass.services.async_register("climate", "set_hvac_mode", broken)
        await z.change(arm=False)
        assert z.pause.record and z.data["pause_status"] == "restoration pending"

        async def ok(call):
            writes.append(call.data["hvac_mode"])
            hass.states.async_set("climate.lab_4", "heat", dict(z.climate.attributes))

        hass.services.async_register("climate", "set_hvac_mode", ok)
        assert not await z.pause.check(ts + 60)
        assert writes == ["off", "heat"] and not z.pause.record
