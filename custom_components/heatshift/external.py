"""Read-only local heat sources. Keep their heat out of thermostat identification."""

import logging
from dataclasses import replace
from datetime import UTC, datetime
from statistics import median

from .thermal import STEP, initial, number, quarters

DEFAULTS = {
    "external_heat": "",
    "external_threshold": 35,
    "external_tail": 60,
    "external_drying": False,
}
UNKNOWN, CLEAR, ACTIVE, HOT = -1, 0, 1, 2


def settings(cfg):
    return {k: cfg.get(k, v) for k, v in DEFAULTS.items()}


def signal(state, threshold):
    """Use climate mode even between sauna relay cycles. Temperature can outlive it."""
    if not state or state.state in ("unknown", "unavailable") or state.attributes.get("restored"):
        return UNKNOWN, None
    domain = state.entity_id.split(".")[0]
    value = state.state
    if domain in ("input_boolean", "switch", "binary_sensor"):
        return {"on": ACTIVE, "off": CLEAR}.get(value, UNKNOWN), None
    if domain not in ("climate", "sensor"):
        return UNKNOWN, None
    climate = domain == "climate"
    unit = state.attributes.get("unit_of_measurement")
    if not climate and unit != "°C":
        return UNKNOWN, None
    temp = number(state.attributes.get("current_temperature") if climate else value, -50, 500)
    if climate and state.attributes.get("temperature_unit", "°C") != "°C":
        return UNKNOWN, None
    if climate and (value == "heat" or state.attributes.get("hvac_action") == "heating"):
        return ACTIVE, temp
    if temp is None:
        return UNKNOWN, None
    return (HOT if temp >= threshold else CLEAR), temp


def validate(hass, cfg, values):
    if (
        values.keys() != DEFAULTS.keys()
        or not isinstance(values["external_heat"], str)
        or type(values["external_threshold"]) not in (int, float)
        or number(values["external_threshold"], 0, 500) is None
        or type(values["external_drying"]) is not bool
        or type(values["external_tail"]) is not int
        or not 0 <= values["external_tail"] <= 360
    ):
        raise ValueError("Check the source, temperature (0–500°C) and cooldown (0–360 minutes).")
    eid = values["external_heat"]
    if values["external_drying"] and (not eid or cfg.get("kind") != "floor"):
        raise ValueError("Floor drying needs a floor zone and a heat source.")
    if not eid:
        return
    if eid in (cfg["thermostat"], cfg.get("air")):
        raise ValueError("Choose a separate heat source.")
    if hass.config.units.temperature_unit != "°C" and eid.startswith("climate."):
        raise ValueError("Choose a Celsius sensor or an on/off source.")
    if signal(hass.states.get(eid), values["external_threshold"])[0] == UNKNOWN:
        raise ValueError("Choose a live climate device, Celsius sensor or on/off source.")


def intervals(events, start, end):
    """Any heat during a bucket counts. Unknown coverage is never clean history."""
    pos, current = 0, UNKNOWN
    result = {}
    for ts in range(start, end, 300):
        while pos < len(events) and events[pos][0] <= ts:
            current = events[pos][1]
            pos += 1
        seen = {current}
        while pos < len(events) and events[pos][0] < ts + 300:
            current = events[pos][1]
            seen.add(current)
            pos += 1
        if ACTIVE in seen or HOT in seen:
            result[ts] = ACTIVE if ACTIVE in seen else HOT
        elif UNKNOWN not in seen:
            result[ts] = CLEAR
    return result


def recorded(hass, source, threshold, now):
    from homeassistant.components.recorder.history import get_significant_states

    start = now - 30 * 86400
    rows = get_significant_states(
        hass,
        datetime.fromtimestamp(start, UTC),
        datetime.fromtimestamp(now, UTC),
        [source],
        significant_changes_only=False,
    )
    return intervals(
        [(s.last_updated.timestamp(), signal(s, threshold)[0]) for s in rows.get(source, [])],
        start,
        now,
    )


def effect(rows, warm, model):
    """Median first complete hour excess at the thermostat, one vote per episode."""
    if not model or not warm:
        return 0, None
    q = {s.ts: s for s in quarters(rows)}
    deltas = []
    previous = None
    used = False
    for t in sorted(warm):
        if previous is None or t != previous + 300:
            used = False
        previous = t
        if used or t % STEP or not all(i in warm for i in range(t, t + 3600, 300)):
            continue
        span = [q.get(i) for i in range(t - STEP, t + 3601, STEP)]
        if None in span or len({s.target for s in span[1:-1]}) != 1:
            continue
        state = initial(span[1], span[0])
        for s in span[1:-1]:
            state = model.advance(state, s.target, s.outside, s.sun)
        deltas.append(span[-1].probe - state.probe)
        used = True
    return len(deltas), round(median(deltas), 3) if len(deltas) >= 3 else None


def after_shutdown(rows, raw):
    """Observed peak above switch-off, without attributing heat to one cause."""
    points = {row.ts: row for row in rows}
    rises = []
    for t, code in raw.items():
        # Require a full preceding half-hour on and a complete hour off.
        if code not in (CLEAR, HOT) or raw.get(t - 300) != ACTIVE:
            continue
        if any(raw.get(u) != ACTIVE for u in range(t - 1800, t, 300)):
            continue
        if any(raw.get(u) not in (CLEAR, HOT) for u in range(t, t + 3600, 300)):
            continue
        span = [points.get(u) for u in range(t, t + 3601, 300)]
        if None in span or len({s.target for s in span}) != 1:
            continue
        rises.append(max(s.probe for s in span) - span[0].probe)
    return len(rises), round(median(rises), 2) if len(rises) >= 3 else None


class Source:
    def __init__(self, cfg, saved=None):
        self.config = settings(cfg)
        # Drying only changes planning. Preserve thermal evidence from earlier versions.
        self.drying = self.config.pop("external_drying") and cfg.get("kind") == "floor"
        self.entity = self.config["external_heat"]
        self.raw = {}
        if saved and saved.get("config") == self.config:
            self.raw = {int(k): v for k, v in saved["raw"].items()}
        self.clean = set()
        self.warm = set()
        self.data = {}
        self.until = 0

    def allowed(self, ts):
        return not self.entity or ts in self.clean

    def slots(self, slots):
        if not self.until:
            return slots
        return [
            replace(x, external=True, drying=self.drying) if x.ts < self.until else x for x in slots
        ]

    async def refresh(self, hass, ts, train, bootstrap):
        if not self.entity:
            return
        threshold = self.config["external_threshold"]
        if train and bootstrap and "recorder" in hass.config.components:
            from homeassistant.components.recorder import get_instance

            try:
                history = await get_instance(hass).async_add_executor_job(
                    recorded, hass, self.entity, threshold, ts
                )
                self.raw.update(history)
            except Exception:
                logging.getLogger(__name__).warning(
                    "Heat source history unavailable", exc_info=True
                )
        code, temp = signal(hass.states.get(self.entity), threshold)
        self.raw[ts] = code
        tail = self.config["external_tail"] * 60
        # Round partial cooldowns up to our five-minute sampling cadence.
        tail = (tail + 299) // 300 * 300
        if train:
            self.raw = {k: v for k, v in self.raw.items() if ts - 30 * 86400 <= k <= ts}
            self.clean.clear()
            self.warm.clear()
            last_heat = None
            clear_since = None
            for t in range(ts - 30 * 86400, ts + 1, 300):
                value = self.raw.get(t, UNKNOWN)
                if value > 0:
                    last_heat = t
                if last_heat is not None and t - last_heat <= tail:
                    self.warm.add(t)
                if value != CLEAR:
                    clear_since = None
                elif clear_since is None:
                    clear_since = t
                if clear_since is not None and t - clear_since >= tail:
                    self.clean.add(t)
        else:
            codes = [self.raw.get(k, UNKNOWN) for k in range(ts, ts - tail - 1, -300)]
            self.clean.discard(ts)
            self.warm.discard(ts)
            if all(v == CLEAR for v in codes):
                self.clean.add(ts)
            if any(v > 0 for v in codes):
                self.warm.add(ts)
        status = (
            "Unavailable"
            if code == UNKNOWN
            else "Heating"
            if code == ACTIVE
            else "Residual heat"
            if ts in self.warm
            else "Inactive"
        )
        # No extrapolation over an entire day. Recheck every five minutes.
        self.until = 0
        if code != UNKNOWN and ts in self.warm:
            last = max(t for t, v in self.raw.items() if v > 0)
            self.until = max(ts + STEP, last + 300 + tail)
        self.data.update(external_status=status, external_temperature=temp)

    def estimate(self, rows, model):
        sessions, delta = effect(rows, self.warm, model)
        stops, rise = after_shutdown(rows, self.raw)
        self.data.update(external_stops=stops, external_peak_rise=rise)
        self.data.update(
            external_sessions=sessions,
            external_delta=delta,
            external_minutes=5 * sum(s.ts in self.warm for s in rows),
        )
        return {"config": self.config, "raw": self.raw}
