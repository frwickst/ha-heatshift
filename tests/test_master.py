"""Integration-wide off must dominate all individual zone settings."""

from unittest.mock import patch

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift.runtime import master

from .lab import lab
from .test_coast import setup
from .test_lab import configure, fake_device, sensors, synthetic


async def test_default_off_and_reload_even_when_zone_allows_control():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        entry = await configure(hass, master_on=False)
        writes = fake_device(hass)
        for _ in range(2):
            z = entry.runtime_data
            assert not master(hass).enabled and z.cfg["allow_control"]
            with pytest.raises(ValueError, match="disabled"):
                await z.change(mode="away", arm=True)
            await z.tick(force=True)
            await z.pause.watchdog(dt_util.utcnow())
            assert not z.armed and z.data == {"status": "disabled"}
            assert not await z.work(z.db.samples, now)
            assert not writes
            assert await hass.config_entries.async_reload(entry.entry_id)


async def test_master_stops_two_zones_and_does_not_rearm():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        zones = []
        writes = fake_device(hass)
        for i in range(2):
            sensors(hass, now, i=i, prices=[8] * 48)
            z = (await configure(hass, i=i, master_on=False)).runtime_data
            zones.append(z)
            await z.work(z.db.append, synthetic(now), now)
        gate = master(hass)
        await gate.set_enabled(True)
        assert not writes
        for z in zones:
            await z.change(mode="away", arm=True, retrain=True)
            assert z.owned and z.armed
        await gate.set_enabled(False)
        assert len(writes) == 4 and all(target == 23.5 for _, target in writes[-2:])
        for z in zones:
            assert not z.armed and not z.owned and z.data["status"] == "disabled"
            await z.tick(force=True)
        await gate.set_enabled(True)
        assert not any(z.armed for z in zones) and len(writes) == 4


async def test_recorder_is_not_read_until_explicit_start():
    async with lab(recorder=True) as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        sensors(hass, now)
        with patch("custom_components.heatshift.runtime.backfill", return_value=[]) as backfill:
            entry = await configure(hass, control=False, master_on=False, bootstrap=True)
            z = entry.runtime_data
            await z.tick(force=True)
            backfill.assert_not_called()
            await master(hass).set_enabled(True)
            backfill.assert_called_once()
            assert z.data["status"] == "learning" and not z.armed


async def test_master_releases_owned_pause():
    async with lab() as hass:
        _, z, writes = await setup(hass)
        await master(hass).set_enabled(False)
        assert writes == ["off", "heat"]
        assert not z.pause.record and not z.armed
        await z.tick(force=True)
        assert len(writes) == 2
