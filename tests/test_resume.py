"""Persist the user's explicit selections across complete HA Core lifecycles."""

from homeassistant.util import dt as dt_util

from custom_components.heatshift.runtime import master

from .lab import lab
from .test_lab import configure, fake_device, sensors, synthetic


def now():
    return int(dt_util.utcnow().timestamp()) // 900 * 900


async def trained(hass, i=0):
    sensors(hass, now(), i, prices=[7] * 48)
    entry = await configure(hass, i)
    z = entry.runtime_data
    await z.work(z.db.append, synthetic(now()), now())
    await z.change(mode="away", arm=True, retrain=True)
    assert z.armed and z.owned
    return entry


async def test_cold_restart_resumes_only_selected_zones(tmp_path):
    async with lab(config_dir=tmp_path) as hass:
        fake_device(hass)
        uid = (await trained(hass)).entry_id
        sensors(hass, now(), 1)
        other = await configure(hass, 1)
        await other.runtime_data.change(mode="balanced")
        other_id = other.entry_id
    async with lab(config_dir=tmp_path) as hass:
        writes = fake_device(hass)
        assert master(hass).enabled
        z = hass.config_entries.async_get_entry(uid).runtime_data
        other = hass.config_entries.async_get_entry(other_id).runtime_data
        assert z.resuming and not z.armed and z.mode == "away"
        assert not other.requested and other.mode == "balanced"
        sensors(hass, now(), prices=[7] * 48)
        hass.states.async_set("sensor.prices", "unavailable")
        await z.retry_start(dt_util.utcnow())
        assert z.resuming and not writes
        sensors(hass, now(), prices=[7] * 48)
        await z.retry_start(dt_util.utcnow())
        assert z.armed and not z.resuming
        assert writes == [("climate.lab_0", 22.5)]
        await master(hass).set_enabled(False)
        assert writes[-1][1] == 23.5
    async with lab(config_dir=tmp_path) as hass:
        assert not master(hass).enabled
        assert not master(hass).saved.zones
        assert all(not z.requested for z in master(hass).zones)


async def test_manual_override_while_offline_cancels_resume(tmp_path):
    async with lab(config_dir=tmp_path) as hass:
        fake_device(hass)
        uid = (await trained(hass)).entry_id
    async with lab(config_dir=tmp_path) as hass:
        writes = fake_device(hass)
        z = hass.config_entries.async_get_entry(uid).runtime_data
        sensors(hass, now())
        hass.states.async_set(
            z.climate.entity_id, "heat", dict(z.climate.attributes, temperature=24)
        )
        await z.retry_start(dt_util.utcnow())
        assert not z.requested and z.notice == "manual override"
        assert not writes and not z.master.saved.zones
        sensors(hass, now())
        await hass.config_entries.async_reload(uid)
        assert not hass.config_entries.async_get_entry(uid).runtime_data.requested
        assert not writes


async def test_cancel_pending_and_never_adopt_restored_thermostat(tmp_path):
    async with lab(config_dir=tmp_path) as hass:
        fake_device(hass)
        uid = (await trained(hass)).entry_id
    async with lab(config_dir=tmp_path) as hass:
        writes = fake_device(hass)
        z = hass.config_entries.async_get_entry(uid).runtime_data
        sensors(hass, now())
        hass.states.async_set(
            z.climate.entity_id, "heat", dict(z.climate.attributes, restored=True)
        )
        await z.retry_start(dt_util.utcnow())
        assert z.resuming and not writes
        await z.change(arm=False)
        sensors(hass, now())
        await z.tick(force=True)
        assert master(hass).enabled and not z.requested and not writes
        assert not z.master.saved.zones


async def test_first_upgrade_from_recorded_switch(tmp_path):
    async with lab(config_dir=tmp_path, recorder=True) as hass:
        fake_device(hass)
        uid = (await trained(hass)).entry_id
        sensors(hass, now(), 1)
        other = await configure(hass, 1)
        await other.runtime_data.change(mode="balanced")
        other_id = other.entry_id
    # Before 1.10 the persisted selection did not exist.
    (tmp_path / ".storage" / "heatshift.control").unlink()
    async with lab(config_dir=tmp_path, recorder=True) as hass:
        assert master(hass).enabled
        assert hass.config_entries.async_get_entry(uid).runtime_data.resuming
        assert not hass.config_entries.async_get_entry(other_id).runtime_data.requested
