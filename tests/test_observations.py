"""Read-only heating measurements, separate from floor control."""

from types import SimpleNamespace

import pytest
from homeassistant.exceptions import Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.heatshift.house import House, house
from custom_components.heatshift.observations import Observations, detect
from custom_components.heatshift.panel import observation_history, set_observations
from custom_components.heatshift.runtime import master

from .lab import lab
from .test_lab import configure, fake_device, sensors
from .test_money import call


def readings(at, hearth, room):
    return {"hearth": dict(value=hearth, updated=at), "room": dict(value=room, updated=at)}


def test_fire_requires_rise_and_ambient_lead_and_handles_cooldown():
    history = []

    def step(at, hearth, room=21):
        values = readings(at, hearth, room)
        fire = detect(at, values, history)
        history.append(dict(at=at, values=values, fire=fire))
        return fire

    assert step(0, 25)["phase"] == "learning"
    assert step(300, 25)["phase"] == "quiet"
    assert step(600, 27, 26)["phase"] == "quiet"
    assert step(900, 30, 26)["phase"] == "likely"
    assert step(1200, 29, 26)["phase"] == "cooling"
    assert step(1500, 28.5, 26)["since"] == 900
    assert step(1800, 26.9, 26)["phase"] == "quiet"
    assert step(3000, 34)["phase"] == "learning"
    assert detect(15000, readings(3000, 34, 21), history)["phase"] == "unknown"
    assert detect(3300, {}, history)["phase"] == "unknown"


def test_continuity_cost_gaps_and_retention(tmp_path):
    hass = SimpleNamespace(config=SimpleNamespace(path=lambda *args: tmp_path / "test.sqlite"))
    cfg = {"hearth": "sensor.wall", "room": "sensor.room", "ac_energy": "sensor.pumps"}
    obs = Observations(hass)
    obs.record(cfg, 900, readings(900, 21, 21), [], {}, 0, None)
    obs = Observations(hass)
    changes = [("sensor.pumps", 900, 0.2)]
    for _ in range(2):
        result = obs.record(cfg, 1200, readings(1200, 24, 21), changes, {900: 15}, 0, 3)
        assert result["samples"] == 2
        assert result["fire"]["phase"] == "likely"
        assert result["meters"]["ac_energy"]["cost"] == pytest.approx(0.03)
    result = obs.record(cfg, 2100, readings(2100, 25, 21), [("sensor.pumps", 1800, 0.25)], {}, 0, 2)
    assert result["meters"]["ac_energy"]["cost"] is None
    assert result["meters"]["ac_energy"]["minutes"] == 10
    assert result["last_fire"] == 1200
    assert obs.history(cfg, 900, 1200)[0]["energy"]["ac_energy"]["kwh"] == 0.2
    assert obs.history(dict(cfg, room="sensor.another"), 900, 3000) == []
    obs.record(cfg, 92 * 86400, {}, [], {}, 92 * 86400, None)
    assert obs.history(cfg, 0, 3000) == []


async def test_observation_settings_and_master_never_control_observed_devices():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now)
        entry = await configure(hass, control=False, master_on=False)
        for key in ("room", "wall"):
            hass.states.async_set("sensor." + key, 21, {"unit_of_measurement": "°C"})
        for key in ("panel", "pumps"):
            hass.states.async_set(
                "sensor." + key,
                1250,
                {"unit_of_measurement": "Wh", "state_class": "total_increasing"},
            )
            hass.states.async_set(
                "climate." + key, "heat", {"temperature": 22, "current_temperature": 21}
            )
        hass.states.async_set("sensor.draw", 0.5, {"unit_of_measurement": "kW"})
        cfg = dict(
            hearth="sensor.wall",
            room="sensor.room",
            pump_1="climate.pumps",
            air_1="sensor.room",
            ac_energy="sensor.pumps",
            ac_power="sensor.draw",
            radiator_1="climate.panel",
            energy_1="sensor.panel",
            ambient_1="sensor.room",
        )

        async def edit(config, previous=None, admin=True):
            return await call(
                hass, set_observations, admin=admin, config=config, previous=previous or {}
            )

        with pytest.raises(Unauthorized):
            await edit(cfg, admin=False)
        for bad in (
            dict(cfg, room="sensor.wall"),
            dict(cfg, energy_1="sensor.pumps"),
            dict(cfg, ac_energy="sensor.room"),
            dict(cfg, bad="sensor.room"),
        ):
            assert "error" in await edit(bad)
        assert (await edit(cfg))["latest"] is None
        assert "error" in await edit({})
        shared = house(hass)
        saved = House(hass)
        await saved.load()
        assert saved.observations.config == cfg
        obs = shared.observations
        gate = master(hass)
        await obs.capture(shared, gate)
        assert obs.latest is None
        await gate.set_enabled(True)
        await obs.capture(shared, gate)
        row = obs.latest
        assert row["values"]["ac_power"]["value"] == 500
        assert row["values"]["energy_1"]["value"] == 1.25
        assert row["values"]["pump_1"]["value"]["target"] == 22
        assert row["fire"]["phase"] == "learning"
        assert (await call(hass, observation_history, days=1))["rows"][0]["at"] == row["at"]
        with pytest.raises(Unauthorized):
            await call(hass, observation_history, admin=False, days=1)
        assert (await edit({}, cfg))["config"] == {}
        assert gate.enabled and not entry.runtime_data.armed and not writes
