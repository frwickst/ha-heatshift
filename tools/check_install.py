"""Load the distribution from a clean HA config without importing the checkout."""

import asyncio
import inspect
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from homeassistant import bootstrap, core, loader


async def run(package):
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        with ZipFile(package) as archive:
            for file in archive.namelist():
                assert (path / file).resolve().is_relative_to(path.resolve())
                assert file.startswith("custom_components/heatshift/")
            archive.extractall(root)
        sys.path.insert(0, root)
        hass = core.HomeAssistant(root)
        loader.async_setup(hass)
        hass.config.skip_pip = True
        try:
            assert await bootstrap.async_from_config_dict(
                {
                    "http": {"server_host": "127.0.0.1", "server_port": 18125},
                    "homeassistant": {
                        "name": "Test",
                        "latitude": 60.0,
                        "longitude": 24.0,
                        "country": "FI",
                        "currency": "EUR",
                        "unit_system": "metric",
                        "time_zone": "Europe/Helsinki",
                        "elevation": 1,
                    },
                },
                hass,
            )
            await hass.async_start()
            await hass.async_block_till_done()
            f = hass.config_entries.flow
            hass.states.async_set(
                "climate.mock",
                "heat",
                {
                    "target_temp_step": 0.5,
                    "min_temp": 4.0,
                    "max_temp": 40.0,
                    "temperature_unit": "°C",
                    "hvac_modes": ["heat", "off"],
                    "current_temperature": 22.0,
                    "temperature": 22.0,
                },
            )
            hass.states.async_set(
                "sensor.out", "-5", {"device_class": "temperature", "unit_of_measurement": "°C"}
            )
            hass.states.async_set("sensor.spot", "9", {"unit_of_measurement": "c/kWh"})
            result = await f.async_init("heatshift", context={"source": "user"})
            result = await f.async_configure(
                result["flow_id"],
                {
                    "name": "Mock",
                    "thermostat": "climate.mock",
                    "kind": "floor",
                    "outside": "sensor.out",
                    "price": "sensor.spot",
                },
            )
            result = await f.async_configure(
                result["flow_id"], {"base": 22.0, "low": 21.0, "high": 23.5}
            )
            result = await f.async_configure(result["flow_id"], {})
            assert result["type"] == "create_entry", result
            await hass.async_block_till_done()
            entry = result["result"]
            zone = entry.runtime_data
            assert Path(inspect.getfile(type(zone))).resolve().is_relative_to(path.resolve())
            assert not zone.armed and not zone.master.enabled and zone.data["status"] == "disabled"
            platforms = {e.domain for e in hass.states.async_all() if "mock_heating" in e.entity_id}
            assert {"sensor", "switch", "select", "button"} <= platforms, platforms
            assert hass.states.get("climate.mock").attributes["temperature"] == 22.0
            assert await hass.config_entries.async_unload(entry.entry_id)
            print(
                "Extracted package loaded successfully from clean config with all four entity platforms. Control off."
            )
        finally:
            await hass.async_stop(force=True)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
