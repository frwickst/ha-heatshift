"""One device per zone. The room and controlled probe have separate bounds."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DEFAULTS, DOMAIN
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
        if not editing:
            entries = self.hass.config_entries.async_entries(DOMAIN)
            if entries:
                prior = entries[-1].options or entries[-1].data
                defaults = {
                    k: prior[k]
                    for k in ("outside", "price", "weather", "home", "load")
                    if k in prior
                }
            for k, domain, token in (("price", "sensor", "nordpool"), ("weather", "weather", "")):
                found = [
                    st.entity_id
                    for st in self.hass.states.async_all(domain)
                    if token in st.entity_id and (k != "price" or st.attributes.get("raw_today"))
                ]
                if len(found) == 1:
                    defaults.setdefault(k, found[0])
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
            elif (
                data.get("air") == data["outside"]
                or data.get("meter")
                and data.get("meter") == data.get("load")
            ):
                errors["base"] = "duplicate_sensor"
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
                vol.Required("outside"): entity("sensor", "temperature"),
                vol.Required("price"): entity("sensor"),
                vol.Optional("weather"): entity("weather"),
                vol.Optional("air"): entity("sensor", "temperature"),
                vol.Optional("home"): entity(
                    ["zone", "binary_sensor", "person", "input_boolean", "device_tracker"]
                ),
                vol.Optional("load"): entity("sensor", "power"),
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
        cfg = {**DEFAULTS, **self.original}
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
        cfg = {**DEFAULTS, **self.original}
        errors = {}
        if user_input is not None:
            values = dict(user_input)
            more = values.pop("advanced", False)
            if values.get("meter") and (
                values.get("meter") == data.get("load") or values.get("phases")
            ):
                errors["base"] = "duplicate_sensor"
            elif values.get("phases") and (
                not values.get("demand") or data["kind"] == "heat_pump" or len(values["phases"]) > 3
            ):
                errors["base"] = "phases"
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
        if not self.original and data["kind"] != "heat_pump":
            entries = self.hass.config_entries.async_entries(DOMAIN)
            prior = (entries[-1].options or entries[-1].data) if entries else {}
            if prior.get("price") == data["price"]:
                cfg["fee"] = prior.get("fee", 0)
            if auto.get("demand"):
                candidates = prior.get("phases") or [
                    st.entity_id
                    for st in self.hass.states.async_all("sensor")
                    if st.entity_id.endswith(
                        ("_active_power_phase_1", "_active_power_phase_2", "_active_power_phase_3")
                    )
                    and st.attributes.get("unit_of_measurement") in ("W", "kW")
                ]
                if 1 <= len(candidates) <= 3:
                    auto["phases"] = list(candidates)
        fields = {
            vol.Optional("demand"): entity("sensor"),
            vol.Optional("phases"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class="power", multiple=True)
            ),
            vol.Optional("meter"): entity("sensor", "power"),
            vol.Required("rated_w", default=cfg["rated_w"]): numeric(0, 50000, 1),
            vol.Required("demand_scale", default=cfg["demand_scale"]): numeric(0, 4, 0.001),
            vol.Required("fee", default=cfg["fee"]): numeric(-100, 100, 0.01),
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
        from .const import SAVINGS

        config = {
            **DEFAULTS,
            **{k: self.original[k] for k in SAVINGS if k in self.original},
            **self.data_in,
            **self.comfort,
            **self.energy,
            **preferences,
        }
        return self.async_create_entry(title=config["name"], data=config)

    async def async_step_preferences(self, user_input=None):
        cfg = {**DEFAULTS, **self.original}
        errors = {}
        if user_input is not None:
            if user_input.get("load_limit") and (
                not self.data_in.get("load") or not self.energy["rated_w"]
            ):
                errors["base"] = "power"
            else:
                return self.finish(user_input)
        fields = {}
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
            step_id="preferences", data_schema=vol.Schema(fields), errors=errors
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
        self.original = dict(self.config_entry.options or self.config_entry.data)
        return await self.sources(user_input, True)
