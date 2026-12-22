"""HeatShift, a local predictor and quarter-hour heating controller."""

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.helpers.event import async_track_utc_time_change

from . import presence
from .const import DOMAIN, PLATFORMS
from .control import journal
from .house import house
from .runtime import Zone, master


async def async_setup(hass, config):
    from pathlib import Path

    from homeassistant.components.http import StaticPathConfig

    await hass.http.async_register_static_paths(
        [StaticPathConfig("/heatshift-assets", str(Path(__file__).parent / "static"), False)]
    )
    from .dashboard import capture_predictions
    from .panel import setup_panel

    async def capture(when):
        await capture_predictions(hass, house(hass), master(hass), when)

    async_track_utc_time_change(hass, capture, minute=55, second=30)

    async def observe(when):
        shared = house(hass)
        await shared.observations.capture(shared, master(hass))

    async_track_utc_time_change(hass, observe, minute=list(range(0, 60, 5)), second=40)
    await setup_panel(hass)
    return True


async def async_setup_entry(hass, entry):
    await house(hass).load()
    await master(hass).load()
    zone = Zone(hass, entry)
    entry.runtime_data = zone
    await zone.start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(
        async_track_utc_time_change(hass, zone.tick, minute=list(range(0, 60, 5)), second=12)
    )
    entry.async_on_unload(async_track_utc_time_change(hass, zone.pause.watchdog, second=0))
    entry.async_on_unload(async_track_utc_time_change(hass, zone.retry_start, second=32))
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, zone.close))
    return True


async def async_unload_entry(hass, entry):
    if not await entry.runtime_data.close():
        return False
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    gate = master(hass)
    await gate.saved.select(entry.entry_id)
    await hass.async_add_executor_job(journal(hass, entry).remove)
    if not any(e.entry_id != entry.entry_id for e in hass.config_entries.async_entries(DOMAIN)):
        await gate.set_enabled(False)
        await gate.saved.remove()
        shared = house(hass)
        async with shared.lock:
            await shared.store.async_remove()
            shared.appliances = []
            shared.presence = presence.automatic()
            shared.mode_defaults = presence.MODE_DEFAULTS.copy()
            shared.values = None
        async with shared.observations.lock:
            shared.observations.config = {}
            shared.observations.latest = None
            await hass.async_add_executor_job(shared.observations.db.remove)
        async with shared.prediction_lock:
            await shared.prediction_store.async_remove()
            shared.predictions = None
