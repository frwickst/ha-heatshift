"""Normalize HA state and local recorder measurements without mixing sensor roles."""

from __future__ import annotations

from datetime import datetime, timezone

from .planner import Policy, epoch, prices
from .thermal import Sample, number


def valid_temperature(state):
    return state is not None and state.attributes.get("unit_of_measurement") in ("°C", "C")


def temperature(state):
    return number(state.state, -70, 75) if valid_temperature(state) else None


def power(state):
    if state is None:
        return None
    v = number(state.state, -100000, 100000)
    if v is None:
        return None
    factor = {"W": 1, "kW": 1000}.get(state.attributes.get("unit_of_measurement"))
    return None if factor is None else v * factor


def quote_map(state, fee):
    if state is None or state.state in ("unknown", "unavailable"):
        return {}
    return prices(state.attributes, state.attributes.get("unit_of_measurement"), fee)


def weather_points(rows):
    out = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        stamp = epoch(row.get("datetime"))
        temp = number(row.get("temperature"), -70, 65)
        if stamp is not None and temp is not None:
            out[stamp] = (temp, number(row.get("uv_index"), 0, 25) or 0.0)
    return out


def read(states, ts, config, price=None, sun=0.0, check_age=True, paused=False):
    """Return a sample or a reason for holding control."""

    def source(key):
        st = states.get(config.get(key))
        if st is None or st.state in ("unavailable", "unknown"):
            return None
        if key == "air" and st.attributes.get("restored"):
            return None
        if (
            key == "air"
            and config.get("air")
            and config["air"] == config.get("air_on_change")
            and not paused
        ):
            return st
        if check_age and key not in ("home",):
            stamp = getattr(st, "last_reported", None) or st.last_updated
            if ts - stamp.timestamp() > config.get("stale_hours", 3) * 3600:
                return None
        return st

    cl = source("thermostat")
    if cl is None or cl.state != ("off" if paused else "heat"):
        return None, "thermostat unavailable or not heating mode"
    if cl.attributes.get("temperature_unit") not in ("°C", "C"):
        return None, "Celsius required"
    probe = number(cl.attributes.get("current_temperature"), -5, 60)
    target = number(cl.attributes.get("temperature"), 0, 60)
    outdoor = source("outside")
    outside = temperature(outdoor)
    if outdoor and getattr(outdoor, "domain", None) == "weather":
        if outdoor.attributes.get("temperature_unit") in ("°C", "C"):
            outside = number(outdoor.attributes.get("temperature"), -70, 75)
    if None in (target, probe):
        return None, "missing temperature"
    air = temperature(source("air"))
    if config.get("air") and (air is None or not 0 <= air <= 45):
        return None, "check room sensor"
    if outside is None or outdoor.attributes.get("restored"):
        return None, "outdoor temperature unavailable"
    demand = source("demand")
    pct = (
        number(demand.state, 0, 100)
        if demand and demand.attributes.get("unit_of_measurement") == "%"
        else None
    )
    meter = power(source("meter"))
    presence = source("home")
    home = None
    if presence:
        if presence.domain == "zone":
            n = number(presence.state, 0, 1000)
            home = n > 0 if n is not None else None
        elif presence.state in ("home", "on", "off", "not_home"):
            home = presence.state in ("home", "on")
    return Sample(
        ts,
        probe,
        target,
        outside,
        air,
        None if pct is None else pct / 100,
        meter if meter is not None and meter >= 0 else None,
        price,
        home,
        power(source("load")),
        sun,
    ), ""


def policy(config, climate):
    step = number(climate.attributes.get("target_temp_step"), 0.05, 5) or config.get("step", 0.5)
    return Policy(
        **{k: config[k] for k in Policy.__dataclass_fields__ if k in config and k != "step"},
        step=step,
    )


def supports(policy, cl):
    if not policy.valid():
        return False
    min_temp = number(cl.attributes.get("min_temp"), -10, 60)
    max_temp = number(cl.attributes.get("max_temp"), -10, 60)
    if min_temp is None or max_temp is None or policy.low < min_temp or policy.high > max_temp:
        return False
    steps = (policy.base - min_temp) / policy.step
    return abs(steps - round(steps)) < 0.001


def backfill(hass, config, now):
    """Read only necessary signals. Never backfill from future data."""
    from homeassistant.components.recorder.history import get_significant_states

    start = now - 10 * 86400
    ids = [
        config[k]
        for k in ("thermostat", "air", "outside", "demand", "meter", "price")
        if config.get(k)
    ]
    history = get_significant_states(
        hass,
        datetime.fromtimestamp(start, timezone.utc),
        datetime.fromtimestamp(now, timezone.utc),
        ids,
        significant_changes_only=False,
    )
    events = sorted(
        ((s.last_updated.timestamp(), s) for series in history.values() for s in series),
        key=lambda p: p[0],
    )
    rows = []
    available = {}
    idx = 0
    for ts in range(start, now, 300):
        while idx < len(events) and events[idx][0] <= ts + 5:
            event = events[idx][1]
            available[event.entity_id] = event
            idx += 1
        st = available.get(config.get("price"))
        quote = quote_map(st, config.get("fee", 0.0)).get(ts - ts % 900) if st else None
        sample, _ = read(available, ts, config, quote)
        if sample:
            rows.append(sample)
    return rows
