"""Request a new fit from local observations."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .entity import ZoneEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Refit(entry.runtime_data, "refit", "Retrain")])


class Refit(ZoneEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self):
        return super().available and self.coordinator.master.enabled

    _attr_icon = "mdi:chart-bell-curve"

    async def async_press(self):
        await self.coordinator.change(retrain=True)
