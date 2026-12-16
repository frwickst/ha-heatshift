"""All entities are local to one thermostat."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class ZoneEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, zone, key, name):
        super().__init__(zone)
        uid = zone.entry.entry_id
        self.key = key
        self._attr_unique_id = f"{uid}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)},
            name=zone.cfg["name"] + " heating",
            manufacturer="HeatShift",
            model=zone.cfg["kind"],
        )
