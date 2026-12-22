"""One independent binding per house-wide signal, outside every zone wizard."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.storage import Store

from . import presence
from .const import DEFAULTS, DOMAIN, SAVINGS
from .inputs import quote_map
from .observations import Observations
from .thermal import number

PREFERENCES = {
    key: DEFAULTS[key]
    for key in (
        *SAVINGS,
        "spread",
        "minimum",
        "no_late_boost",
        "night_start",
        "night_end",
        "night_drop",
        "away_drop",
        "fee",
    )
}
LIMITS = {
    "pause_limit": (0, 120),
    "pause_buffer": (0.1, 2),
    "pause_cents": (0, 100),
    "ideal": (17, 30),
    "normal_min": (17, 30),
    "normal_max": (17, 30),
    "boost_max": (17, 30),
    "mild_min": (17, 30),
    "deep_min": (17, 30),
    "peak_margin": (0, 100),
    "mild_eur": (0, 100),
    "deep_eur": (0, 100),
    "spread": (0, 100),
    "minimum": (1, 16),
    "night_start": (0, 23),
    "night_end": (0, 23),
    "night_drop": (0, 10),
    "away_drop": (0, 10),
    "fee": (-100, 100),
}


def validate_defaults(values):
    if values.keys() != PREFERENCES.keys() or type(values["no_late_boost"]) is not bool:
        raise ValueError("Refresh to load the latest settings.")
    for key, bounds in LIMITS.items():
        v = values[key]
        if type(v) not in (int, float) or number(v, *bounds) is None:
            raise ValueError(f"Check the range for {key.replace('_', ' ')}.")
    if any(values[k] % 1 for k in ("minimum", "night_start", "night_end")):
        raise ValueError("Use whole hours and whole numbers of quarters.")
    if values["pause_limit"] % 15:
        raise ValueError("Set the pause duration in 15-minute steps.")
    if (
        not values["deep_min"]
        <= values["mild_min"]
        <= values["normal_min"]
        < values["ideal"]
        < values["normal_max"]
        <= values["boost_max"]
    ):
        raise ValueError(
            "Keep the preferred temperature inside the normal range, reductions below it and preheating above it."
        )
    if values["mild_eur"] > values["deep_eur"]:
        raise ValueError("Deep reductions must save at least as much as mild reductions.")


def overrides(local):
    # Older entries carried a copy of every factory setting.
    keys = local.get("overrides", [k for k, v in PREFERENCES.items() if local.get(k, v) != v])
    return {k: local[k] for k in keys if k in local and k in PREFERENCES}


KEYS = ("load", "weather", "price")
STORAGE = f"{DOMAIN}.house"


def settings(entry):
    return entry.options or entry.data


def common(entries, key):
    """Only inherit a value when the existing zones agree."""
    values = [settings(entry).get(key) for entry in entries]
    if values and all(value == values[0] for value in values):
        return values[0]
    return None


def compatible(key, state):
    if not state:
        return False
    if key == "weather":
        return state.domain == "weather" and state.attributes.get("temperature_unit") in ("°C", "C")
    if state.domain != "sensor":
        return False
    if key == "load":
        return state.attributes.get("unit_of_measurement") in ("W", "kW")
    return key == "price" and bool(quote_map(state, 0))


def infer(hass, key):
    domain = "weather" if key == "weather" else "sensor"
    candidates = [
        st.entity_id
        for st in hass.states.async_all(domain)
        if (key != "load" or st.entity_id.endswith("_meter_active_power")) and compatible(key, st)
    ]
    return candidates[0] if len(candidates) == 1 else None


class House:
    def __init__(self, hass):
        self.hass = hass
        self.store = Store(hass, 1, STORAGE)
        self.prediction_store = Store(hass, 1, f"{DOMAIN}.household_predictions")
        self.prediction_lock = asyncio.Lock()
        self.predictions = None
        self.appliances = []
        self.observations = Observations(hass)
        self.presence = presence.automatic()
        self.mode_defaults = presence.MODE_DEFAULTS.copy()
        self.lock = asyncio.Lock()
        self.values = None
        self.defaults = PREFERENCES.copy()
        self.updating = False

    async def load(self):
        if self.values is not None:
            return
        async with self.lock:
            if self.values is not None:
                return
            saved = await self.store.async_load()
            if saved is not None:
                self.presence = saved.get("presence", presence.automatic())
                self.mode_defaults = {**presence.MODE_DEFAULTS, **saved.get("mode_defaults", {})}
                self.appliances = saved.get("appliances", [])
                self.observations.config = saved.get("observations", {})
                self.values = saved.get("sources", saved)
                self.defaults = {**PREFERENCES, **saved.get("defaults", {})}
                return
            self.defaults = PREFERENCES.copy()
            entries = self.hass.config_entries.async_entries(DOMAIN)
            values = {}
            for key in KEYS:
                if entries and any(key in settings(e) for e in entries):
                    value = common(entries, key)
                    if value is None and any(settings(e).get(key) for e in entries):
                        # Preserve differing legacy bindings until explicitly replaced.
                        continue
                else:
                    value = infer(self.hass, key)
                    if key == "load" and any(settings(e).get("meter") == value for e in entries):
                        value = None
                values[key] = value
            if entries:
                await self.store.async_save(values)
            self.values = values

    def effective(self, local):
        cfg = {**local, **self.values, **self.defaults, **overrides(local)}
        if not cfg.get("outside"):
            cfg["outside"] = cfg.get("weather")
        if cfg.get("demand") and not cfg.get("meter") and cfg.get("kind") != "heat_pump":
            if not cfg.get("phases") and cfg.get("load"):
                phases = [f"{cfg['load']}_phase_{i}" for i in (1, 2, 3)]
                cfg["phases"] = [
                    s for s in phases if compatible("load", self.hass.states.get(s))
                ] or [cfg["load"]]
        return cfg

    def local(self, cfg):
        """Keep implicit bindings out of edits, including panel quick tuning."""
        return {k: v for k, v in cfg.items() if k not in self.values}

    async def change(self, key, entity_id, previous):
        """Save exactly one setting. A stale browser cannot overwrite another edit."""
        async with self.lock:
            if key not in KEYS or previous != self.values.get(key):
                raise ValueError("Shared settings changed. Refresh and try again.")
            if entity_id is not None and not compatible(key, self.hass.states.get(entity_id)):
                raise ValueError("Choose a compatible source with current readings.")
            if key in self.values and entity_id == previous:
                return
            entries = self.hass.config_entries.async_entries(DOMAIN)
            active = [e for e in entries if e.state == ConfigEntryState.LOADED]
            if any(
                z.requested or z.owned or z.pause.record for z in (e.runtime_data for e in active)
            ):
                raise ValueError(
                    "Disarm all zones and wait for restoration before changing sources."
                )
            if key == "load":
                if any(x["meter"] == entity_id for x in self.appliances):
                    raise ValueError("Choose a household meter separate from scheduled loads.")
                if entity_id and any(settings(e).get("meter") == entity_id for e in entries):
                    raise ValueError("A dedicated circuit meter cannot measure household power.")
                if not entity_id and any(settings(e).get("load_limit") for e in entries):
                    raise ValueError("Remove the household power limit before clearing main power.")
            await self._commit(active, {**self.values, key: entity_id}, self.defaults)

    async def set_defaults(self, values, previous):
        async with self.lock:
            if self.values is None or previous != self.defaults:
                raise ValueError("Household settings changed. Refresh and try again.")
            validate_defaults(values)
            active = []
            for e in self.hass.config_entries.async_entries(DOMAIN):
                cfg = {**values, **overrides(settings(e))}
                try:
                    validate_defaults(cfg)
                except ValueError as exc:
                    raise ValueError(f"Check overrides in {e.title}. {exc}") from exc
                if e.state != ConfigEntryState.LOADED:
                    continue
                z = e.runtime_data
                if z.requested or z.owned or z.pause.record:
                    raise ValueError(
                        "Disarm all zones and wait for restoration before editing defaults."
                    )
                if z.mode == "savings" and cfg["ideal"] != z.cfg["ideal"]:
                    lo, hi = (
                        ("air_low", "air_high") if z.cfg["kind"] == "floor" else ("low", "high")
                    )
                    if not z.cfg.get(lo, 100) <= cfg["ideal"] <= z.cfg.get(hi, -100):
                        raise ValueError(
                            f"Preferred temperature falls outside the limits for {e.title}."
                        )
                if any(z.cfg[k] != v for k, v in cfg.items()):
                    active.append(e)
            await self._commit(active, self.values, dict(values))

    async def save(self, **changes):
        """Persist the complete household under the caller's lock, before publishing edits."""
        data = dict(
            sources=self.values,
            defaults=self.defaults,
            appliances=self.appliances,
            observations=self.observations.config,
            presence=self.presence,
            mode_defaults=self.mode_defaults,
        )
        await self.store.async_save({**data, **changes})

    async def _commit(self, active, sources, defaults):
        self.updating = True
        try:
            await self.save(sources=sources, defaults=defaults)
            self.values = sources
            self.defaults = defaults
            failures = []
            for entry in active:
                if not await self.hass.config_entries.async_reload(entry.entry_id):
                    failures.append(entry.title)
            if failures:
                raise ValueError(
                    "Saved. Check the zones that failed to reload: " + ", ".join(failures)
                )
        finally:
            self.updating = False


def house(hass):
    if STORAGE not in hass.data:
        hass.data[STORAGE] = House(hass)
    return hass.data[STORAGE]
