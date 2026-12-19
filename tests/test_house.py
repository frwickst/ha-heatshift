"""Integration-wide sources and upgrade compatibility on a temporary HA instance."""

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift.house import KEYS, House, house
from custom_components.heatshift.inputs import read
from custom_components.heatshift.runtime import master

from .lab import lab
from .test_lab import configure, fake_device, sensors


async def test_three_independent_sources_survive_reload_with_master_off():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        entries = []
        for i in range(2):
            sensors(hass, now, i)
            entry = await configure(hass, i, control=False, master_on=False)
            assert set(KEYS).isdisjoint(entry.data)
            entries.append(entry)
        shared = house(hass)
        expected = dict(load=None, weather=None, price="sensor.prices")
        assert shared.values == expected
        hass.states.async_set("sensor.total", 1.2, {"unit_of_measurement": "kW"})
        hass.states.async_set(
            "weather.house", "cloudy", {"temperature_unit": "°C", "temperature": -3}
        )
        hass.states.async_set("sensor.other", 3, dict(hass.states.get("sensor.prices").attributes))
        for key, source in (
            ("load", "sensor.total"),
            ("weather", "weather.house"),
            ("price", "sensor.other"),
        ):
            await shared.change(key, source, expected[key])
            expected[key] = source
            persisted = House(hass)
            await persisted.load()
            assert persisted.values == expected
            for entry in entries:
                z = entry.runtime_data
                assert {k: z.cfg[k] for k in KEYS} == expected
                assert z.cfg["outside"] == "sensor.outside"
                assert not z.armed and z.data == {"status": "disabled"}
        with pytest.raises(ValueError, match="changed"):
            await shared.change("price", None, "sensor.prices")
        with pytest.raises(ValueError, match="compatible"):
            await shared.change("load", "sensor.prices", "sensor.total")
        cfg = shared.effective(dict(thermostat="climate.lab_0", demand="sensor.pi_0"))
        assert cfg["phases"] == ["sensor.total"]
        obs, reason = read({st.entity_id: st for st in hass.states.async_all()}, now, cfg)
        assert not reason and obs.outside == -3 and obs.load == 1200
        assert not master(hass).enabled and not writes


async def test_legacy_sources_migrate_without_arbitrary_choice():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        entries = []
        for i in range(2):
            sensors(hass, now, i)
            entry = await configure(hass, i, master_on=False)
            old = dict(
                entry.data,
                load="sensor.total",
                weather=f"weather.provider_{i}",
                price="sensor.prices",
            )
            hass.config_entries.async_update_entry(
                entry, **({"data": old} if i == 0 else {"options": old})
            )
            entries.append(entry)
        shared = house(hass)
        await shared.store.async_remove()
        shared.values = None
        for i, entry in enumerate(entries):
            assert await hass.config_entries.async_reload(entry.entry_id)
            assert entry.runtime_data.cfg["weather"] == f"weather.provider_{i}"
        assert shared.values == dict(load="sensor.total", price="sensor.prices")
        hass.states.async_set("weather.new", "sunny", {"temperature_unit": "°C", "temperature": 4})
        await shared.change("weather", "weather.new", None)
        assert all(e.runtime_data.cfg["weather"] == "weather.new" for e in entries)
        assert not master(hass).enabled


async def test_change_during_observation_preserves_gate_and_rejects_control():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        entry = await configure(hass)
        shared = house(hass)
        entry.runtime_data.armed = True
        with pytest.raises(ValueError, match="Disarm"):
            await shared.change("price", None, "sensor.prices")
        entry.runtime_data.armed = False
        await shared.change("price", None, "sensor.prices")
        assert master(hass).enabled and not entry.runtime_data.armed
        assert "electricity price" in entry.runtime_data.data["status"]


async def test_appliance_bindings_are_admin_only_persistent_and_non_actuating():
    from custom_components.heatshift.panel import set_appliances

    from .test_money import call

    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now)
        await configure(hass, control=False, master_on=False)
        hass.states.async_set("sensor.charger", 0, {"unit_of_measurement": "kW"})
        hass.states.async_set("sensor.departure", "unavailable", {"device_class": "timestamp"})
        items = [dict(meter="sensor.charger", start="sensor.departure", watts=8000, minutes=50)]
        from homeassistant.exceptions import Unauthorized

        with pytest.raises(Unauthorized):
            await call(hass, set_appliances, admin=False, previous=[], items=items)
        assert "error" in await call(hass, set_appliances, previous=[], items=items * 2)
        assert await call(hass, set_appliances, previous=[], items=items) is True
        assert "error" in await call(hass, set_appliances, previous=[], items=[])
        shared = house(hass)
        with pytest.raises(ValueError):
            await shared.change("load", "sensor.charger", None)
        await shared.set_defaults({**shared.defaults, "ideal": 21.5}, shared.defaults)
        new = House(hass)
        await new.load()
        assert new.appliances == items and not writes
        assert await call(hass, set_appliances, previous=items, items=[]) is True
