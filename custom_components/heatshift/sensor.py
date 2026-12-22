"""Forecasts and model diagnostics."""

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .entity import ZoneEntity

RELAY = {
    "estimated_saving_today": ("Estimated saving from confirmed control today", "EUR"),
    "estimated_minutes_today": ("Estimated saving coverage today", "min"),
    "relay_state": ("Relay activity", None),
    "relay_w": ("Relay power estimate", "W"),
    "relay_rating": ("Relay load rating", "W"),
    "relay_pairs": ("Matched power cycles", None),
    "relay_minutes": ("Controlled minutes compared today", "min"),
    "relay_actual": ("Controlled relay cost today", "EUR"),
    "relay_static": ("Matching static cost today", "EUR"),
    "relay_vs_static": ("Relay saving versus static today", "EUR"),
    "relay_evidence": ("Savings evidence", None),
    "relay_missing": ("Missing plan minutes today", "min"),
    "relay_advisory_delta": ("Advisory difference today", "EUR"),
    "relay_advisory": ("Advisory minutes today", "min"),
    "relay_unverified": ("Unverified minutes today", "min"),
    "relay_uncertainty": ("Baseline error allowance today", "EUR"),
    "relay_gain": ("Observed floor response", "°C/kWh"),
    "relay_delayed": ("Delayed heat fraction", "%"),
    "relay_cooling": ("Floor cooling rate", "°C/h"),
    "relay_reserve": ("Estimated floor reserve", "kWh"),
    "relay_limit": ("Estimated floor limit in", "min"),
    **{
        f"relay_{key}_{period}": (f"Relay {name} {label}", unit)
        for period, label in [("today", "today"), ("month", "this month"), ("year", "this year")]
        for key, name, unit in [
            ("energy", "energy", "kWh"),
            ("runtime", "run time", "min"),
            ("cost", "cost", "EUR"),
            ("minutes", "coverage", "min"),
            ("priced", "priced coverage", "min"),
        ]
    },
}

METRICS = {
    "duty_bias": ("Held-out energy bias", "kWh"),
    "duty_mae": ("Held-out quarter error", "kWh"),
    "shadow_net": ("Experimental cycle after reserve", "EUR"),
    "shadow_target": ("Experimental target only", "°C"),
    "external_status": ("External heat", None),
    **RELAY,
    "status": ("Status", None),
    "action": ("Strategy", None),
    "target": ("Recommended target", "°C"),
    "probe": ("Controlled temperature", "°C"),
    "predicted": ("Predicted temperature in 2 h", "°C"),
    "air": ("Room air", "°C"),
    "air_predicted": ("Predicted room air in 2 h", "°C"),
    "phase": ("Heating phase", None),
    "pause_status": ("Pause status", None),
    "pause_check": ("Pause power check", None),
    "cooling_runs": ("Cooling episodes", None),
    "cooling_range": ("Validated cooling horizon", "min"),
    "cooling_error": ("Cooling prediction error", "°C"),
    "restart_lead": ("Restart lead time", "min"),
    "pause_available": ("Available pause now", "min"),
    "pause_minutes": ("Planned pause", "min"),
    "remaining": ("Pause remaining", "min"),
    "pause_gain": ("Incremental pause saving", "EUR"),
    "shifted_kwh": ("Peak electricity avoided", "kWh"),
    "payback_kwh": ("Recovery electricity change", "kWh"),
    "precharge_kwh": ("Extra electricity before pause", "kWh"),
    "coast_energy": ("Electricity replaceable by stored heat", "kWh"),
    "probe_limit_in": ("Forecast probe limit", "min"),
    "air_limit_in": ("Forecast air limit", "min"),
    "pause_start": ("Pause begins", None),
    "resume_at": ("Resume heating", None),
    "coast": ("Time above target", "min"),
    "stored": ("Estimated usable heat", "kWh"),
    "energy": ("Forecast electricity", "kWh"),
    "savings": ("Forecast cost difference", "EUR"),
    "power_method": ("Power attribution", None),
    "power_source": ("Power source", None),
    "cost_rate": ("Heating cost rate", "c/h"),
    "demand_pct": ("Reported heating demand", "%"),
    "observed_target": ("Observed target", "°C"),
    "observed_outside": ("Outdoor temperature", "°C"),
    "circuit_w": ("Circuit rating", "W"),
    "heating_w": ("Heating power", "W"),
    "matches": ("Matched validation pulses", None),
    "tested": ("Validation pulses", None),
    "demand_scale": ("Demand multiplier", None),
    "cost_today": ("Heating cost today", "EUR"),
    "energy_today": ("Heating energy today", "kWh"),
    "coverage_today": ("Priced coverage today", "%"),
    "outside_today": ("Outside comfort today", "min"),
    "observed_today": ("Observed today", "min"),
    "outside_forecast": ("Forecast outside comfort", "min"),
    "cost": ("Forecast heating cost", "EUR"),
    "static_cost": ("Forecast static cost", "EUR"),
    "remaining_saving_today": ("Forecast saving remaining today", "EUR"),
    "planned_saving_tomorrow": ("Forecast saving tomorrow", "EUR"),
    "vs_static": ("Forecast saving versus static", "EUR"),
    "static_cost_today": ("Modeled static cost today", "EUR"),
    "plan_cost_today": ("Modeled plan cost today", "EUR"),
    "vs_static_today": ("Simulated plan difference today", "EUR"),
    "comparison_minutes_today": ("Compared today", "min"),
    "baseline_cost": ("Forecast usual cost", "EUR"),
    "usual": ("Usual target", "°C"),
    "low": ("Lower limit", "°C"),
    "high": ("Upper limit", "°C"),
    "air_low": ("Minimum room air", "°C"),
    "air_high": ("Maximum room air", "°C"),
    "tier": ("Savings comfort band", None),
    "net": ("Savings after recovery", "EUR"),
    "incremental": ("Extra saving from cooler room", "EUR"),
    "recovery": ("Recovery allowance", "EUR"),
    "room_min": ("Current room minimum", "°C"),
    "room_max": ("Current room maximum", "°C"),
    "coolest": ("Forecast lowest room temperature", "°C"),
    "warmest": ("Forecast highest room temperature", "°C"),
    "below_normal": ("Forecast below normal", "min"),
    "charging": ("Planned preheating", "min"),
    "day_average": ("Average daily price", "c/kWh"),
    "price": ("Price with fees", "c/kWh"),
    "error": ("Probe prediction error", "°C"),
    "air_error": ("Room prediction error", "°C"),
    "persistence": ("Unchanged temperature error", "°C"),
    "validation_count": ("Validation windows", None),
    "learning_observations": ("Learning readings", None),
    "learning_quarters": ("Usable learning intervals", None),
    "learning_changes": ("Learning target changes", None),
    "learning_windows": ("Available validation windows", None),
    "learning_eta": ("Earliest validation", None),
    "model_samples": ("Training intervals", None),
    "energy_source": ("Demand model", None),
    "horizon": ("Price intervals", None),
}


async def async_setup_entry(hass, entry, async_add_entities):
    # Retire only our discontinued forecast sensors. Preserve the journal and other entities.
    registry = er.async_get(hass)
    for key in (
        "timed_cost",
        "vs_timed",
        "timed_cost_today",
        "vs_timed_today",
        "relay_timed",
        "relay_vs_timed",
    ):
        uid = f"{entry.entry_id}_{key}"
        eid = registry.async_get_entity_id("sensor", DOMAIN, uid)
        if eid and registry.async_get(eid).config_entry_id == entry.entry_id:
            registry.async_remove(eid)
    cfg = entry.runtime_data.cfg

    def enabled(key):
        if key in RELAY:
            return (
                cfg["kind"] == "floor" or (cfg["kind"] == "room" and cfg.get("rated_w"))
            ) and not cfg.get("meter")
        if key.startswith("air") and key != "air_limit_in":
            return bool(cfg.get("air"))
        if key == "stored":
            return cfg["kind"] == "floor" and cfg["capacity"] > 0
        return True

    async_add_entities(
        Reading(entry.runtime_data, key, name, unit)
        for key, (name, unit) in METRICS.items()
        if enabled(key)
    )


class Reading(ZoneEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"schedule", "off_curve"})

    def __init__(self, zone, key, name, unit):
        super().__init__(zone, key, name)
        self._attr_native_unit_of_measurement = unit
        if key in ("pause_start", "resume_at", "learning_eta"):
            self._attr_device_class = "timestamp"
        if unit and not key.endswith("_today") and key not in RELAY:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:chart-line" if unit else "mdi:home-thermometer-outline"
        if (
            key.startswith(("learning_", "duty_", "shadow_"))
            or key in RELAY
            or key
            in (
                "error",
                "air_error",
                "persistence",
                "validation_count",
                "model_samples",
                "energy_source",
                "horizon",
            )
        ):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        if self.key == "external_status" and not self.coordinator.cfg.get("external_heat"):
            return "Not configured"
        value = self.coordinator.data.get(self.key)
        if self.key in RELAY or self.key in (
            "power_method",
            "circuit_w",
            "heating_w",
            "cost_rate",
            "energy_today",
            "cost_today",
            "coverage_today",
        ):
            value = self.coordinator.observer.readings().get(self.key, value)
        if value is not None and self.key in ("pause_start", "resume_at", "learning_eta"):
            from datetime import UTC, datetime

            return datetime.fromtimestamp(value, UTC)
        return round(value, 3) if isinstance(value, float) else value

    @property
    def extra_state_attributes(self):
        if self.key == "shadow_target":
            trial = self.coordinator.data.get("shadow", {})
            return {
                k: trial[k]
                for k in ("reason", "gross", "margin", "reserve", "until", "targets")
                if k in trial
            }
        if self.key == "duty_mae":
            checks = self.coordinator.data.get("checks", {})
            return {
                k: checks[k]
                for k in (
                    "start",
                    "end",
                    "training",
                    "checks",
                    "reference",
                    "valid",
                    "cost_bias",
                    "temperature",
                )
                if k in checks
            }
        if self.key == "external_status":
            return {
                k: v
                for k, v in self.coordinator.data.items()
                if k.startswith("external_") and k != self.key
            }
        if self.key == "cooling_range":
            d = self.coordinator.data
            return {
                "validation_windows": d.get("cooling_windows"),
                "restart_samples": d.get("restart_samples"),
            }
        if self.key == "pause_available":
            return {"off_curve": self.coordinator.data.get("off_curve", [])}
        if self.key == "target":
            d = self.coordinator.data
            return {
                "schedule": d.get("schedule", []),
                "zone": self.coordinator.cfg["name"],
                "arrival": d.get("arrival"),
                "base": self.coordinator.cfg["base"],
                "kind": self.coordinator.cfg["kind"],
                **{
                    k: d.get(k)
                    for k in ("probe", "air", "predicted", "action", "status", "error", "price")
                },
            }
        if self.key == "status":
            return {
                "forecast_available": self.coordinator.data.get("weather", False),
                "control_enabled": self.coordinator.armed,
                "household_mode": self.coordinator.data.get("household_mode"),
                "away": self.coordinator.data.get("away"),
                "kind": self.coordinator.cfg["kind"],
            }
        return None
