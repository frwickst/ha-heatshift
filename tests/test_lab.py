"""Exercise entry setup, entities, actuation and recovery on real Home Assistant Core."""

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util

from custom_components.heatshift.const import DOMAIN
from custom_components.heatshift.thermal import Sample
from tools.replay import load

from .lab import lab


def stamps(now, prices):
    return [
        {
            "start": datetime.fromtimestamp(now + i * 900, timezone.utc).isoformat(),
            "end": datetime.fromtimestamp(now + i * 900 + 900, timezone.utc).isoformat(),
            "value": p,
        }
        for i, p in enumerate(prices)
    ]


async def configure(
    hass, i=0, control=True, air=False, options=False, extra=None, master_on=True, bootstrap=False
):
    from custom_components.heatshift.runtime import master

    if master_on:
        await master(hass).set_enabled(True)
    entrydata = {
        "name": f"Lab {i}",
        "thermostat": f"climate.lab_{i}",
        "kind": "floor" if i != 4 else "room",
    }
    if air:
        entrydata["air"] = f"sensor.room_{i}"
    if extra:
        # Seed the already configured house, independent of the thermostat wizard.
        from custom_components.heatshift.house import house

        await house(hass).load()
        for key, value in extra.items():
            await house(hass).change(key, value, house(hass).values.get(key))
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["step_id"] == "user", result
    assert {"load", "price", "weather"}.isdisjoint(result["data_schema"].schema)
    form = await hass.config_entries.flow.async_configure(result["flow_id"], entrydata)
    assert form["step_id"] == "bounds", form
    bounds = {
        "low": 21.0,
        "base": 23.5,
        "high": 25.0,
    }
    if air:
        bounds.update(air_low=16.0, air_high=24.0)
    done = await hass.config_entries.flow.async_configure(form["flow_id"], bounds)
    assert done["step_id"] == "energy"
    done = await hass.config_entries.flow.async_configure(
        done["flow_id"], {"demand": f"sensor.pi_{i}", "advanced": True}
    )
    assert done["step_id"] == "preferences"
    done = await hass.config_entries.flow.async_configure(
        done["flow_id"],
        {"allow_control": control, "bootstrap": bootstrap, "outside": "sensor.outside"},
    )
    assert done["type"] == "create_entry", done
    entry = done["result"]
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED, entry.state
    return entry


def sensors(hass, now, i=0, obs=None, prices=None):
    def put(*args):
        hass.states.async_set(*args, timestamp=float(now) if obs else None)

    put(
        f"climate.lab_{i}",
        "heat",
        {
            "friendly_name": f"Lab {i}",
            "temperature_unit": "°C",
            "target_temp_step": 0.5,
            "temperature": obs.target if obs else 23.5,
            "current_temperature": obs.probe if obs else 23.5,
            "hvac_modes": ["heat", "off"],
            "min_temp": 4.0,
            "max_temp": 40.0,
            "supported_features": 1,
        },
    )
    put(
        "sensor.outside",
        obs.outside if obs else 0.0,
        {"unit_of_measurement": "°C", "device_class": "temperature"},
    )
    put(f"sensor.pi_{i}", (obs.demand or 0.0) * 100 if obs else 0.0, {"unit_of_measurement": "%"})
    put(
        f"sensor.room_{i}",
        obs.air if obs and obs.air else 21.0,
        {"unit_of_measurement": "°C", "device_class": "temperature"},
    )
    put(
        "sensor.prices",
        "4",
        {
            "unit_of_measurement": "c/kWh",
            "raw_today": stamps(now, prices or [2] * 8 + [40] * 12 + [5] * 36),
        },
    )


def fake_device(hass):
    writes = []

    async def set_target(call):
        entity = call.data["entity_id"]
        if isinstance(entity, list):
            entity = entity[0]
        assert entity.startswith("climate.lab_")
        state = hass.states.get(entity)
        target = call.data["temperature"]
        writes.append((entity, target))
        hass.states.async_set(entity, "heat", {**state.attributes, "temperature": target})

    hass.services.async_register("climate", "set_temperature", set_target)
    return writes


def synthetic(now):
    # Deterministic fixture for actuator edge cases. Private replay uses no fabricated training rows.
    t = 23.5
    points = []
    for j in range(2400):
        target = 23.5 + ([0, 1.5, 0, -1][(j // 24) % 4])
        points.append(
            Sample(
                now + (j - 2400) * 300,
                t,
                target,
                0.0,
                None,
                max(0.0, min(1.0, 0.2 + (target - t) * 0.24)),
            )
        )
        t += 0.08 * (target - t)
    return points


def entity(hass, domain, label):
    matches = [
        s.entity_id
        for s in hass.states.async_all(domain)
        if s.attributes.get("friendly_name", "").endswith(label)
    ]
    assert len(matches) == 1, matches
    return matches[0]


@pytest.mark.asyncio
async def test_core():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        entry = await configure(hass)
        writes = fake_device(hass)
        zone = entry.runtime_data
        assert not zone.armed and zone.data["status"] == "learning"
        await zone.work(zone.db.append, synthetic(now), now)
        await zone.change(retrain=True)
        assert zone.validation.ready, zone.validation
        assert zone.data["target"] >= 21 and zone.data["schedule"]
        assert not writes
        profile = entity(hass, "select", "Profile")
        switch = entity(hass, "switch", "Automatic control")

        async def service(domain, action, **kw):
            await hass.services.async_call(domain, action, kw, blocking=True)

        await service("select", "select_option", entity_id=profile, option="away")
        assert not writes
        await service("switch", "turn_on", entity_id=switch)
        assert writes == [("climate.lab_0", 22.5)], (writes, zone.data["status"])
        await service("switch", "turn_off", entity_id=switch)
        assert writes[-1][1] == 23.5
        await service("switch", "turn_on", entity_id=switch)
        state = hass.states.get("climate.lab_0")
        hass.states.async_set(state.entity_id, "heat", {**state.attributes, "temperature": 24.0})
        await zone.tick(force=True)
        assert not zone.armed and zone.data["status"] == "manual override"
        assert len(writes) == 3
        sensors(hass, now)
        await service("switch", "turn_on", entity_id=switch)
        hass.states.async_set("sensor.prices", "unavailable")
        await zone.tick(force=True)
        assert not zone.armed and writes[-1][1] == 23.5
        sensors(hass, now)
        await service("switch", "turn_on", entity_id=switch)
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert [v for _, v in writes[-2:]] == [23.5, 22.5]
        assert entry.runtime_data.data["status"] == "controlling"
        assert entry.runtime_data.master.enabled and entry.runtime_data.armed
        assert entry.runtime_data.model
        path = zone.db.path
        assert await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        assert not path.exists()


@pytest.mark.skipif("HEAT_TRACES" not in os.environ, reason="supply a local trace directory")
@pytest.mark.asyncio
async def test_local_history():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        for i in range(5):
            trace = load(Path(os.environ["HEAT_TRACES"]) / f"zone{i}.csv")
            obs = next(x for x in reversed(trace) if x.air is not None or i not in (0, 3))
            prices = [p.price for p in trace if p.ts % 900 == 0 and p.price is not None][-96:]
            sensors(hass, now, i, obs, prices)
            entry = await configure(hass, i, False, i in (0, 3))
            zone = entry.runtime_data
            from dataclasses import replace

            shift = now - (trace[-1].ts // 900 + 1) * 900
            await zone.work(zone.db.append, [replace(p, ts=p.ts + shift) for p in trace], now)
            await zone.change(mode="advisory", retrain=True)
            assert zone.model and zone.validation.count >= 48
            print("Zone", i, zone.data["status"], zone.validation, zone.data.get("target"))
            assert not zone.armed and zone.data.get("schedule")
            assert await hass.config_entries.async_unload(entry.entry_id)


async def test_history_and_options():
    from homeassistant.components.recorder import get_instance

    from custom_components.heatshift.inputs import backfill

    async with lab(recorder=True) as hass:
        assert "recorder" in hass.config.components
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        entry = await configure(hass, control=False)
        zone = entry.runtime_data
        recorder = get_instance(hass)
        await recorder.async_block_till_done()
        prior = await recorder.async_add_executor_job(backfill, hass, zone.cfg, now + 1800)
        assert any(p.probe == 23.5 and p.target == 23.5 for p in prior)
        writes = fake_device(hass)
        with pytest.raises(ValueError):
            await zone.change(arm=True)
        assert not writes
        options = hass.config_entries.options
        form = await options.async_init(entry.entry_id)
        next_form = await options.async_configure(
            form["flow_id"],
            {"kind": "floor"},
        )
        assert next_form["step_id"] == "bounds"
        result = await options.async_configure(
            next_form["flow_id"], {"low": 23.5, "base": 23.0, "high": 24.0}
        )
        assert result["errors"]["base"] == "bounds"
        done = await options.async_configure(
            result["flow_id"], {"low": 22.5, "base": 23.0, "high": 24.0}
        )
        done = await options.async_configure(done["flow_id"], {})
        done = await options.async_configure(done["flow_id"], {})
        assert done["type"] == "create_entry", done
        await hass.async_block_till_done()
        assert entry.runtime_data.cfg["base"] == 23.0
        assert not entry.runtime_data.armed
        assert not writes
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_failsafe_and_manual_without_first_write():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now, prices=[8] * 48)
        entry = await configure(hass)
        zone = entry.runtime_data
        writes = fake_device(hass)
        await zone.work(zone.db.append, synthetic(now), now)
        await zone.change(mode="balanced", retrain=True, arm=True)
        assert zone.armed and not writes
        cl = hass.states.get("climate.lab_0")
        hass.states.async_set(cl.entity_id, "heat", {**cl.attributes, "temperature": 24.0})
        await zone.tick(force=True)
        assert not zone.armed and zone.notice == "manual override"
        sensors(hass, now)
        await zone.change(mode="away", arm=True)
        assert writes[-1][1] == 22.5
        hass.states.async_set("sensor.outside", "unavailable")
        await zone.tick()
        assert not zone.armed and writes[-1][1] == 23.5
        sensors(hass, now)
        await zone.change(arm=True)
        hass.states.async_set(cl.entity_id, "off", dict(cl.attributes))
        await zone.tick()
        assert not zone.armed and len(writes) == 3
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_failure_after_owned_setpoint():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now, prices=[8] * 48)
        entry = await configure(hass)
        zone = entry.runtime_data
        writes = fake_device(hass)
        await zone.work(zone.db.append, synthetic(now), now)
        await zone.change(mode="away", arm=True, retrain=True)
        assert zone.owned and writes[-1][1] == 22.5

        async def fail(call):
            raise RuntimeError("unavailable test device")

        hass.services.async_register("climate", "set_temperature", fail)
        await zone.change(arm=False)
        assert not zone.armed and zone.owned
        writes = fake_device(hass)
        await zone.tick()
        assert writes[-1][1] == 23.5 and zone.owned is None
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_two_zone_shared_power_and_handover():
    from homeassistant.components.weather import DOMAIN as WEATHER
    from homeassistant.core import SupportsResponse

    from custom_components.heatshift.inputs import policy

    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        zones = []

        async def forecast(call):
            return {
                "weather.lab": {
                    "forecast": [
                        {
                            "datetime": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                            "temperature": -13.0,
                            "uv_index": 1.0,
                        }
                    ]
                }
            }

        hass.services.async_register(
            WEATHER, "get_forecasts", forecast, supports_response=SupportsResponse.ONLY
        )
        hass.states.async_set("weather.lab", "cloudy", {"temperature_unit": "°C"})
        hass.states.async_set(
            "sensor.house", "2.1", {"unit_of_measurement": "kW", "device_class": "power"}
        )
        for i in [0, 1]:
            sensors(hass, now, i, prices=[7] * 56)
            entry = await configure(
                hass, i, extra={"weather": "weather.lab", "load": "sensor.house"}
            )
            zone = entry.runtime_data
            assert zone.forecast[now] == (-13.0, 1.0)
            zone.cfg.update(load_limit=3500.0, rated_w=1000.0)
            await zone.work(zone.db.append, synthetic(now), now)
            await zone.change(mode="balanced", arm=True, retrain=True)
            assert zone.armed
            zones.append(zone)
        writes = fake_device(hass)
        for z in zones:
            data = {"target": 24.5}
            await z.apply(
                now, Sample(now, 23.5, 23.5, 0.0, load=2100), policy(z.cfg, z.climate), data
            )
        assert len(writes) == 1 and data["action"] == "deferred by shared power limit"
        await zones[0].change(arm=False)
        assert writes[-1][1] == 23.5
        for z in zones:
            assert await hass.config_entries.async_unload(z.entry.entry_id)


async def test_restore_survives_unavailability():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now, prices=[7] * 48)
        entry = await configure(hass)
        z = entry.runtime_data
        writes = fake_device(hass)
        await z.work(z.db.append, synthetic(now), now)
        await z.change(mode="away", arm=True, retrain=True)
        assert writes[-1][1] == 22.5
        cl = z.climate
        hass.states.async_set(cl.entity_id, "unavailable")
        await z.tick()
        assert not z.armed and z.owned
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        z = entry.runtime_data
        assert z.owned
        hass.states.async_set(cl.entity_id, "heat", dict(cl.attributes))
        await z.tick()
        assert writes[-1][1] == 23.5 and z.owned is None and not z.armed
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.skipif("HEAT_TRACES" not in os.environ, reason="supply a local trace directory")
async def test_real_model_with_mock_thermostat():
    # Advance virtual quarter boundaries through recorded profiles. The device is a test double.
    from dataclasses import replace

    from custom_components.heatshift.thermal import quarters

    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        trace = load(Path(os.environ["HEAT_TRACES"]) / "zone0.csv")
        q = quarters(trace)
        pivot = len(q) * 3 // 4
        shift = now - q[pivot].ts
        training = [replace(x, ts=x.ts + shift) for x in trace if x.ts < q[pivot].ts]
        sensors(hass, now)
        entry = await configure(hass)
        zone = entry.runtime_data
        await zone.work(zone.db.append, training, now)
        # A separate fit in HA is checked against a genuinely later part of the trace.
        await zone.change(mode="balanced", retrain=True)
        assert zone.validation.ready and zone.model.source == "demand"
        writes = fake_device(hass)
        await zone.change(arm=True)
        for step in range(16):
            p = q[pivot + step]
            ts = p.ts + shift
            current = zone.climate.attributes["temperature"]
            future = [
                x.price for x in trace if x.ts % 900 == 0 and x.price is not None and x.ts >= p.ts
            ][:48]
            sensors(hass, ts, obs=replace(p, target=current), prices=future)
            await zone.tick(datetime.fromtimestamp(ts, timezone.utc), force=True)
            assert zone.armed and zone.data["status"] == "controlling", (
                step,
                zone.notice,
                zone.data.get("status"),
            )
        assert writes and all(21 <= t <= 25 and t % 0.5 == 0 for _, t in writes)
        print("Isolated writes with recorded model", len(writes))
        await zone.change(arm=False)
        assert zone.climate.attributes["temperature"] == 23.5
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_stale_and_unconfirmed_restore():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        entry = await configure(hass)
        z = entry.runtime_data
        writes = fake_device(hass)
        await z.work(z.db.append, synthetic(now), now)
        await z.change(mode="away", arm=True, retrain=True)
        assert z.armed and writes[-1][1] == 22.5

        async def unacknowledged(call):
            pass

        hass.services.async_register("climate", "set_temperature", unacknowledged)
        await z.tick(datetime.fromtimestamp(now + 5 * 3600, timezone.utc))
        assert not z.armed and z.owned
        writes = fake_device(hass)
        await z.tick()
        assert writes[-1][1] == 23.5 and z.owned is None
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_reject_duplicate_and_handle_missing_telemetry():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        entry = await configure(hass, air=True)
        flow = hass.config_entries.flow
        request = await flow.async_init(DOMAIN, context={"source": "user"})
        result = await flow.async_configure(
            request["flow_id"],
            {
                "name": "Duplicate",
                "thermostat": "climate.lab_0",
                "kind": "floor",
            },
        )
        assert result["type"] == "abort" and result["reason"] == "already_configured"
        writes = fake_device(hass)
        hass.states.async_set("sensor.room_0", "unknown")
        await entry.runtime_data.tick()
        assert entry.runtime_data.data["status"] == "check room sensor"
        assert not writes
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_weather_recovery_respects_manual_target():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now, prices=[8] * 48)
        entry = await configure(hass)
        zone = entry.runtime_data
        writes = fake_device(hass)
        await zone.work(zone.db.append, synthetic(now), now)
        await zone.change(mode="away", retrain=True, arm=True)
        for override in (False, True):
            assert zone.armed and writes[-1][1] == 22.5
            hass.states.async_set("sensor.outside", "unavailable")
            await zone.tick()
            assert zone.resuming and not zone.armed and writes[-1][1] == 23.5
            await zone.tick()
            sensors(hass, now, prices=[8] * 48)
            if override:
                cl = hass.states.get("climate.lab_0")
                hass.states.async_set(cl.entity_id, "heat", {**cl.attributes, "temperature": 24.0})
            await zone.retry_start(dt_util.utcnow())
        assert not zone.requested and zone.notice == "manual override"
        assert writes[-1][1] == 23.5
