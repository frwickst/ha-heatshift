"""Heating preferences."""

from homeassistant.components.select import SelectEntity

from .entity import ZoneEntity
from .planner import MODES


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Profile(entry.runtime_data, "profile", "Profile")])


class Profile(ZoneEntity, SelectEntity):
    _attr_options = list(MODES)

    @property
    def available(self):
        return super().available and self.coordinator.master.enabled

    _attr_icon = "mdi:tune"

    @property
    def current_option(self):
        return self.coordinator.mode

    async def async_select_option(self, option):
        await self.coordinator.change(mode=option)
