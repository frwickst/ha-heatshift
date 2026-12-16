"""Offline Home Assistant Core with a private temporary config and no discovery."""

import asyncio
import tempfile
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

from homeassistant import bootstrap, core

from custom_components.heatshift.const import DOMAIN


@asynccontextmanager
async def lab(recorder=False, config_dir=None):
    with nullcontext(config_dir) if config_dir else tempfile.TemporaryDirectory() as root:
        path = Path(root)
        if not (path / "custom_components").exists():
            (path / "custom_components").symlink_to(
                Path(__file__).resolve().parents[1] / "custom_components"
            )
        hass = core.HomeAssistant(str(root))
        from homeassistant import loader

        loader.async_setup(hass)
        hass.config.skip_pip = True
        hass.config.time_zone = "Europe/Helsinki"
        try:
            await bootstrap.async_from_config_dict(
                {
                    **({"recorder": {"commit_interval": 1}} if recorder else {}),
                    "http": {"server_host": "127.0.0.1", "server_port": 18124},
                    "homeassistant": {
                        "name": "Offline",
                        "latitude": 60.0,
                        "longitude": 24.0,
                        "elevation": 1,
                        "unit_system": "metric",
                        "time_zone": "Europe/Helsinki",
                        "country": "FI",
                        "currency": "EUR",
                    },
                },
                hass,
            )
            await hass.async_start()
            await hass.async_block_till_done()
            yield hass
        finally:
            await hass.async_stop(force=True)


if __name__ == "__main__":

    async def main():
        async with lab() as hass:
            print("started", hass.state, hass.config.components)
            flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
            print(flow["type"], flow.get("step_id"))

    asyncio.run(main())
