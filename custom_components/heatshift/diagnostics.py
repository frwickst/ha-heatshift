"""No raw history, addresses, identifiers or occupant state."""

from dataclasses import asdict


async def async_get_config_entry_diagnostics(hass, entry):
    zone = entry.runtime_data
    return {
        "mode": zone.mode,
        "enabled": zone.master.enabled,
        "armed": zone.armed,
        "kind": zone.cfg["kind"],
        "status": zone.data.get("status"),
        "validation": asdict(zone.validation),
        "model_source": zone.model.source if zone.model else None,
        "model_samples": zone.model.count if zone.model else 0,
    }
