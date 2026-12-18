"""One device per zone. The room and controlled probe have separate bounds."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DEFAULTS, DOMAIN
from .house import PREFERENCES, common, house, overrides
from .inputs import policy, supports
from .thermal import number


def entity(domains, device_class=None):
    kwargs = {"domain": domains}
    if device_class:
        kwargs["device_class"] = device_class
    return selector.EntitySelector(selector.EntitySelectorConfig(**kwargs))


def numeric(lo, hi, step=0.5):
    return selector.NumberSelector(
        selector.NumberSelectorConfig(min=lo, max=hi, step=step, mode="box")
    )


class Wizard:
    async def sources(self, user_input, editing):
        errors = {}
        defaults = self.original if editing else {}
        entries = self.hass.config_entries.async_entries(DOMAIN)
        self.inherited = house(self.hass).defaults.copy()
        if not editing:
            for key in ("outside", "home", "phases"):
                value = common(entries, key)
                if value is not None:
                    self.inherited[key] = value
        fixed = {"thermostat": defaults["thermostat"], "name": defaults["name"]} if editing else {}
        if user_input is not None:
            data = {**fixed, **user_input}
            cl = self.hass.states.get(data["thermostat"])
            if (
                not cl
                or "heat" not in cl.attributes.get("hvac_modes", [])
                or cl.attributes.get("temperature_unit") != "°C"
            ):
                errors["thermostat" if not editing else "base"] = "invalid_thermostat"
            elif data.get("air") and data["kind"] != "floor":
                errors["air"] = "air_role"
            elif not data["name"].strip():
                errors["name"] = "required"
            elif data.get("air") and data["air"] == (
                self.original if editing else self.inherited
            ).get("outside"):
                errors["air"] = "duplicate_sensor"
            else:
                if not editing:
                    await self.async_set_unique_id(data["thermostat"])
                    self._abort_if_unique_id_configured()
                    self.original = {}
                self.data_in = data
                return await self.async_step_bounds()
        fields = {}
        if not editing:
            fields[vol.Required("name")] = str
            fields[vol.Required("thermostat")] = entity("climate")
        fields.update(
            {
                vol.Required(
                    "kind", default=defaults.get("kind", "floor")
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["floor", "room", "heat_pump"], mode="dropdown"
                    )
                ),
                vol.Optional("air"): entity("sensor", "temperature"),
            }
        )
        return self.async_show_form(
            step_id="init" if editing else "user",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), defaults),
            errors=errors,
        )

    async def async_step_bounds(self, user_input=None):
        data = self.data_in
        cl = self.hass.states.get(data["thermostat"])
        if cl is None:
            return self.async_abort(reason="unavailable")
        errors = {}
        if user_input is not None:
            config = {**DEFAULTS, **data, **user_input}
            if not supports(policy(config, cl), cl):
                errors["base"] = "bounds"
            elif config.get("air") and config["kind"] != "floor":
                errors["base"] = "air_role"
            else:
                self.comfort = user_input
                return await self.async_step_energy()
        cfg = {**DEFAULTS, **self.inherited, **self.original}
        current = number(cl.attributes.get("temperature"), 5, 45) or 21
        fields = {
            vol.Required(k, default=cfg.get(k, v)): numeric(4, 45, 0.1)
            for k, v in (("low", current - 1), ("base", current), ("high", current + 1.5))
        }
        if data.get("air"):
            fields.update(
                {
                    vol.Required("air_low", default=cfg.get("air_low", 19)): numeric(5, 35, 0.1),
                    vol.Required("air_high", default=cfg.get("air_high", 23)): numeric(5, 35, 0.1),
                }
            )
        return self.async_show_form(
            step_id="bounds",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={"probe": data["kind"]},
        )

    async def async_step_energy(self, user_input=None):
        data = self.data_in
        cfg = {**DEFAULTS, **self.inherited, **self.original}
        errors = {}
        if user_input is not None:
            values = dict(user_input)
            more = values.pop("advanced", False)
            shared = house(self.hass).values or {}
            if values.get("meter") and values["meter"] == shared.get(
                "load", self.original.get("load")
            ):
                errors["base"] = "duplicate_sensor"
            elif values.get("demand_scale") and not values.get("rated_w"):
                errors["base"] = "rating"
            else:
                self.energy = values
                if more or self.original:
                    return await self.async_step_preferences()
                return self.finish({})
        auto = {}
        related = "sensor." + data["thermostat"].split(".")[1] + "_pi_heating_demand"
        if not self.original and self.hass.states.get(related):
            auto["demand"] = related
        fields = {
            vol.Optional("demand"): entity("sensor"),
            vol.Optional("meter"): entity("sensor", "power"),
            vol.Required("rated_w", default=cfg["rated_w"]): numeric(0, 50000, 1),
            vol.Required("demand_scale", default=cfg["demand_scale"]): numeric(0, 4, 0.001),
        }
        if not self.original:
            fields[vol.Required("advanced", default=False)] = bool
        return self.async_show_form(
            step_id="energy",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(fields), {**auto, **self.original}
            ),
            errors=errors,
        )

    def finish(self, preferences):
        from . import external
        from .const import SAVINGS

        config = {
            **DEFAULTS,
            **house(self.hass).defaults,
            **{k: self.original[k] for k in SAVINGS if k in self.original},
            **{k: self.original[k] for k in external.DEFAULTS if k in self.original},
            **self.data_in,
            **self.comfort,
            **self.energy,
            **preferences,
        }
        if config.get("air") and config["air"] == self.original.get("air_on_change"):
            config["air_on_change"] = config["air"]
        if not preferences and not self.original:
            config.update(self.inherited)
        config["overrides"] = [k for k in PREFERENCES if config[k] != house(self.hass).defaults[k]]
        for key in ("load", "weather", "price"):
            # Only legacy zones with conflicting sources retain individual bindings.
            if key in self.original and key not in (house(self.hass).values or {}):
                config[key] = self.original[key]
        if config.get("meter") or not config.get("demand") or config["kind"] == "heat_pump":
            config.pop("phases", None)
        return self.async_create_entry(title=config["name"], data=config)

    async def async_step_preferences(self, user_input=None):
        cfg = {**DEFAULTS, **self.inherited, **self.original}
        errors = {}
        if user_input is not None:
            shared = house(self.hass).values or {}
            phases = user_input.get("phases", [])
            outside = user_input.get("outside")
            if user_input.get("load_limit") and (
                not shared.get("load", self.original.get("load")) or not self.energy["rated_w"]
            ):
                errors["base"] = "power"
            elif outside and self.data_in.get("air") == outside:
                errors["outside"] = "duplicate_sensor"
            elif len(phases) > 3 or len(set(phases)) != len(phases):
                errors["phases"] = "phases"
            else:
                return self.finish(user_input)
        fields = {
            vol.Optional("outside"): entity("sensor", "temperature"),
            vol.Optional("home"): entity(
                ["zone", "binary_sensor", "person", "input_boolean", "device_tracker"]
            ),
            vol.Required("fee", default=cfg["fee"]): numeric(-100, 100, 0.01),
        }
        if (
            self.energy.get("demand")
            and not self.energy.get("meter")
            and self.data_in["kind"] != "heat_pump"
        ):
            fields[vol.Optional("phases")] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="power", multiple=True)
            )
        for key, lo, hi, step in [
            ("capacity", 0, 100, 0.01),
            ("load_limit", 0, 100000, 1),
            ("spread", 0, 100, 0.1),
            ("away_drop", 0, 10, 0.5),
            ("night_drop", 0, 10, 0.5),
            ("night_start", 0, 23, 1),
            ("night_end", 0, 23, 1),
            ("minimum", 1, 16, 1),
            ("stale_hours", 0.5, 24, 0.5),
        ]:
            fields[vol.Required(key, default=cfg[key])] = numeric(lo, hi, step)
        for key in ("no_late_boost", "bootstrap", "allow_control", "allow_pause"):
            fields[vol.Required(key, default=cfg[key])] = bool
        return self.async_show_form(
            step_id="preferences",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), cfg),
            errors=errors,
        )


class Flow(Wizard, config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self.sources(user_input, False)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()


class Options(Wizard, config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        local = self.config_entry.options or self.config_entry.data
        self.original = {**local, **house(self.hass).defaults, **overrides(local)}
        return await self.sources(user_input, True)
