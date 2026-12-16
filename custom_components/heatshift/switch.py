"""Explicit automatic-control selection, including pending startup validation."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError

from .entity import ZoneEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Automatic(entry.runtime_data, "automatic", "Automatic control")])


class Automatic(ZoneEntity, SwitchEntity):
    _attr_icon = "mdi:thermostat-auto"

    @property
    def is_on(self):
        return self.coordinator.requested

    async def async_turn_on(self, **kwargs):
        try:
            await self.coordinator.change(arm=True)
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc
        if not self.coordinator.armed:
            raise HomeAssistantError(self.coordinator.data.get("status", "Control unavailable"))

    async def async_turn_off(self, **kwargs):
        await self.coordinator.change(arm=False)
