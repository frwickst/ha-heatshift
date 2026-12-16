"""One independent binding per house-wide signal, outside every zone wizard."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .inputs import quote_map

KEYS = ("load", "weather", "price")
STORAGE = f"{DOMAIN}.house"


def settings(entry):
    return entry.options or entry.data


def common(entries, key):
    """Only inherit a value when the existing zones agree."""
    values = [settings(entry).get(key) for entry in entries]
    if values and all(value == values[0] for value in values):
        return values[0]
    return None


def compatible(key, state):
    if not state:
        return False
    if key == "weather":
        return state.domain == "weather" and state.attributes.get("temperature_unit") in ("°C", "C")
    if state.domain != "sensor":
        return False
    if key == "load":
        return state.attributes.get("unit_of_measurement") in ("W", "kW")
    return key == "price" and bool(quote_map(state, 0))


def infer(hass, key):
    domain = "weather" if key == "weather" else "sensor"
    candidates = [
        st.entity_id
        for st in hass.states.async_all(domain)
        if (key != "load" or st.entity_id.endswith("_meter_active_power")) and compatible(key, st)
    ]
    return candidates[0] if len(candidates) == 1 else None


class House:
    def __init__(self, hass):
        self.hass = hass
        self.store = Store(hass, 1, STORAGE)
        self.lock = asyncio.Lock()
        self.values = None
        self.updating = False

    async def load(self):
        if self.values is not None:
            return
        async with self.lock:
            if self.values is not None:
                return
            saved = await self.store.async_load()
            if saved is not None:
                self.values = saved
                return
            entries = self.hass.config_entries.async_entries(DOMAIN)
            values = {}
            for key in KEYS:
                if entries and any(key in settings(e) for e in entries):
                    value = common(entries, key)
                    if value is None and any(settings(e).get(key) for e in entries):
                        # Preserve differing legacy bindings until explicitly replaced.
                        continue
                else:
                    value = infer(self.hass, key)
                    if key == "load" and any(settings(e).get("meter") == value for e in entries):
                        value = None
                values[key] = value
            if entries:
                await self.store.async_save(values)
            self.values = values

    def effective(self, local):
        cfg = {**local, **self.values}
        if not cfg.get("outside"):
            cfg["outside"] = cfg.get("weather")
        if cfg.get("demand") and not cfg.get("meter") and cfg.get("kind") != "heat_pump":
            if not cfg.get("phases") and cfg.get("load"):
                phases = [f"{cfg['load']}_phase_{i}" for i in (1, 2, 3)]
                cfg["phases"] = [
                    s for s in phases if compatible("load", self.hass.states.get(s))
                ] or [cfg["load"]]
        return cfg

    def local(self, cfg):
        """Keep implicit bindings out of edits, including panel quick tuning."""
        return {k: v for k, v in cfg.items() if k not in self.values}

    async def change(self, key, entity_id, previous):
        """Save exactly one setting. A stale browser cannot overwrite another edit."""
        async with self.lock:
            if key not in KEYS or previous != self.values.get(key):
                raise ValueError("Shared settings changed. Refresh and try again.")
            if entity_id is not None and not compatible(key, self.hass.states.get(entity_id)):
                raise ValueError("Choose a compatible source with current readings.")
            if key in self.values and entity_id == previous:
                return
            entries = self.hass.config_entries.async_entries(DOMAIN)
            active = [e for e in entries if e.state == ConfigEntryState.LOADED]
            if any(z.armed or z.owned or z.pause.record for z in (e.runtime_data for e in active)):
                raise ValueError(
                    "Disarm all zones and wait for restoration before changing sources."
                )
            if key == "load":
                if entity_id and any(settings(e).get("meter") == entity_id for e in entries):
                    raise ValueError("A dedicated circuit meter cannot measure household power.")
                if not entity_id and any(settings(e).get("load_limit") for e in entries):
                    raise ValueError("Remove the household power limit before clearing main power.")
            self.updating = True
            try:
                values = {**self.values, key: entity_id}
                await self.store.async_save(values)
                self.values = values
                failures = []
                for entry in active:
                    if not await self.hass.config_entries.async_reload(entry.entry_id):
                        failures.append(entry.title)
                if failures:
                    raise ValueError(
                        "Saved. Check the zones that failed to reload: " + ", ".join(failures)
                    )
            finally:
                self.updating = False


def house(hass):
    if STORAGE not in hass.data:
        hass.data[STORAGE] = House(hass)
    return hass.data[STORAGE]
