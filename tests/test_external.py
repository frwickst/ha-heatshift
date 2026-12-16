"""External heat never commands its source or replaces protection against cold."""

from types import SimpleNamespace

from homeassistant.core import State as Entity
from homeassistant.util import dt as dt_util

from custom_components.heatshift import external as ext
from custom_components.heatshift.panel import detail, tune
from custom_components.heatshift.planner import Policy, Slot, plan
from custom_components.heatshift.thermal import Model, Sample, State

from .lab import lab
from .test_lab import configure, fake_device, sensors
from .test_money import call

SOURCE = "climate.stove"
MODEL = Model((0,) * 6, None, None, "demand", 200)


def test_signal():
    assert ext.signal(Entity(SOURCE, "heat", {"current_temperature": 22}), 35) == (ext.ACTIVE, 22)
    assert ext.signal(Entity(SOURCE, "off", {"current_temperature": 35}), 35) == (ext.HOT, 35)
    assert ext.signal(Entity(SOURCE, "off", {"current_temperature": 30}), 35) == (ext.CLEAR, 30)
    assert ext.signal(Entity("switch.fire", "on"), 35) == (ext.ACTIVE, None)
    assert ext.signal(Entity("sensor.fire", "66", {"unit_of_measurement": "°C"}), 35) == (
        ext.HOT,
        66,
    )
    assert ext.signal(Entity("sensor.fire", "66", {"unit_of_measurement": "W"}), 35) == (
        ext.UNKNOWN,
        None,
    )
    assert ext.signal(Entity(SOURCE, "unavailable", {"current_temperature": 60}), 35) == (
        ext.UNKNOWN,
        None,
    )


async def test_history_partial_intervals_cooldown_and_missing():
    events = [(2, 0), (620, 1), (690, 0), (932, 2), (1199, 0), (2200, -1)]
    raw = ext.intervals(events, 0, 2400)
    assert raw == {300: 0, 600: 1, 900: 2, 1200: 0, 1500: 0, 1800: 0}
    source = ext.Source({"external_heat": SOURCE, "external_tail": 10})
    source.raw = raw
    states = {SOURCE: Entity(SOURCE, "off", {"current_temperature": 25})}
    hass = SimpleNamespace(states=states)
    await source.refresh(hass, 2400, True, False)
    assert source.clean == {1800}
    assert source.warm == {600, 900, 1200, 1500}
    assert not source.allowed(2100)
    states[SOURCE] = Entity(SOURCE, "heat")
    await source.refresh(hass, 2700, False, False)
    assert source.until > 2700
    states.clear()
    await source.refresh(hass, 3000, False, False)
    assert not source.until and not source.allowed(3000)


def test_session_estimates_and_gaps():
    rows = [Sample(t, 21 + t / 3600, 21, 5) for t in range(0, 28800, 300)]
    warm = {t for t in range(900, 27900, 300) if (t - 900) % 7200 < 5400}
    assert ext.effect(rows, warm, MODEL) == (4, 1.0)
    assert ext.effect(rows[:48], warm, MODEL) == (2, None)
    assert ext.effect([r for r in rows if r.ts != 2400], warm, MODEL) == (3, 1.0)


def test_heat_protection_and_hold():
    p = Policy(23, 24, 25.5)
    slots = [Slot(t * 900, 5, 0, 12) for t in range(8)]
    state = State(24, None)
    assert plan(MODEL, state, slots, p, previous=25.5, hold=2).target == 25.5
    source = ext.Source({"external_heat": SOURCE})
    source.until = 3600
    warm = source.slots(slots)
    assert [s.external for s in warm] == [True] * 4 + [False] * 4
    assert plan(MODEL, state, warm, p, previous=25.5, hold=2).target == 24
    assert plan(MODEL, State(22, None), warm, p).target == 25.5


async def test_tune_and_reload():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        writes = fake_device(hass)
        hass.states.async_set(SOURCE, "off", {"current_temperature": 65})
        entry = await configure(hass)
        zone = entry.runtime_data
        old = detail(zone)
        msg = dict(
            zone=old["id"],
            settings=old["settings"],
            original=old["settings"],
            previous_external=old["external"],
        )
        config = dict(ext.DEFAULTS, external_heat=SOURCE)
        for bad in (
            dict(config, external_heat=old["thermostat"]),
            dict(config, external_tail=-1),
            dict(config, external_heat="sensor.missing"),
        ):
            assert "error" in await call(hass, tune, external=bad, **msg)
        assert await call(hass, tune, external=config, **msg) is True
        assert zone.data.get("external_status") == "Residual heat", zone.data
        assert "error" in await call(hass, tune, external=old["external"], **msg)
        assert entry.options["external_heat"] == SOURCE
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.runtime_data.data["external_status"] == "Residual heat"
        assert not writes
