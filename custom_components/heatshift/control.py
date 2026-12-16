"""Persist user decisions, never a schedule or an instruction to switch a heater off."""

import asyncio
import logging
import sqlite3

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .house import settings
from .storage import Journal

_LOGGER = logging.getLogger(__name__)


def journal(hass, entry):
    return Journal(hass.config.path(".storage", f"{DOMAIN}_{entry.entry_id}.sqlite"))


def previous_session(hass, candidates, now):
    """Import explicit switches from a running pre-persistence installation once.

    Require agreement with the zone's last status, identity and recent sampling.
    In particular neither an active profile nor allow_control proves it was on.
    """
    from homeassistant.components.recorder.history import get_last_state_changes

    def last(entity):
        states = get_last_state_changes(hass, 1, entity).get(entity, [])
        return states[-1] if states else None

    enabled = False
    armed = {}
    for uid, thermostat, db, status_id, switch_id in candidates:
        if not db.path.is_file():
            continue
        try:
            if not db.recent_source(thermostat, now):
                continue
        except (sqlite3.Error, ValueError):
            continue
        status = last(status_id)
        if (
            not status
            or status.state in ("unknown", "unavailable")
            or status.state.startswith("disabled")
        ):
            continue
        flag = status.attributes.get("control_enabled")
        if type(flag) is not bool:
            continue
        enabled = True
        if flag and status.state in ("controlling", "coasting") and switch_id:
            switch = last(switch_id)
            if switch and switch.state == "on":
                armed[uid] = thermostat
    return enabled, armed


class ControlState:
    """Save master and zone selections atomically, including unloaded zones."""

    def __init__(self, hass):
        self.hass = hass
        self.store = Store(hass, 1, f"{DOMAIN}.control")
        self.lock = asyncio.Lock()
        self.loaded = False
        self.enabled = False
        self.zones = {}
        self.guides = {}

    async def legacy(self):
        hass = self.hass
        if "recorder" not in hass.config.components:
            return False, {}
        from homeassistant.components.recorder import get_instance

        registry = er.async_get(hass)
        candidates = []
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.disabled_by:
                continue
            uid = entry.entry_id
            status = registry.async_get_entity_id("sensor", DOMAIN, f"{uid}_status")
            switch = registry.async_get_entity_id("switch", DOMAIN, f"{uid}_automatic")
            if status:
                candidates.append(
                    (uid, settings(entry)["thermostat"], journal(hass, entry), status, switch)
                )
        if not candidates:
            return False, {}
        return await get_instance(hass).async_add_executor_job(
            previous_session, hass, candidates, int(dt_util.utcnow().timestamp())
        )

    async def load(self):
        async with self.lock:
            if self.loaded:
                return
            saved = await self.store.async_load()
            if saved is not None:
                self.enabled = saved.get("enabled") is True
                self.zones = dict(saved.get("zones", {})) if self.enabled else {}
                self.guides = dict(saved.get("guides", {})) if self.enabled else {}
            else:
                try:
                    self.enabled, self.zones = await self.legacy()
                except Exception:
                    _LOGGER.warning(
                        "Unable to verify previous HeatShift state. Starting off", exc_info=True
                    )
                    self.enabled, self.zones = False, {}
                await self.write()
            self.loaded = True

    async def write(self):
        await self.store.async_save(
            {"enabled": self.enabled, "zones": dict(self.zones), "guides": dict(self.guides)}
        )

    async def set_master(self, value):
        async with self.lock:
            self.enabled = value
            self.zones.clear()
            self.guides.clear()
            await self.write()
            self.loaded = True

    async def select(self, uid, thermostat=None, guide=None):
        async with self.lock:
            if not self.enabled or (
                self.zones.get(uid) == thermostat and self.guides.get(uid) == guide
            ):
                return
            if thermostat and guide:
                self.guides[uid] = dict(guide)
            else:
                self.guides.pop(uid, None)
            if thermostat:
                self.zones[uid] = thermostat
            else:
                self.zones.pop(uid, None)
            await self.write()

    async def remove(self):
        async with self.lock:
            self.enabled = False
            self.zones.clear()
            self.guides.clear()
            await self.store.async_remove()
            self.loaded = True
