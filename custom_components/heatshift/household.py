"""Replace only loads that can be removed from the same historical meter samples."""

from collections import defaultdict
from datetime import datetime
from statistics import mean, median

from .thermal import STEP, number


def scheduled(state, tz, watts, minutes, now, stop):
    """Average watts for each overlapping five minutes, including partial edges."""
    if not state or state.state in ("unknown", "unavailable") or state.attributes.get("restored"):
        return {}
    try:
        dt = datetime.fromisoformat(state.state)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        at = dt.timestamp()
    except (ValueError, OverflowError, OSError):
        return {}
    end = at + minutes * 60
    return {
        t: watts * max(0, min(end, t + 300) - max(t, at)) / 300
        for t in range(max(now, int(at // 300) * 300), min(stop, int(end) + 1), 300)
        if t < end
    }


def decompose(readings, components, now, tz, start, stop):
    """Paired residual medians only. Fallback is the original whole-home profile."""
    if not components:
        return {}
    days = defaultdict(list)
    for t, power in readings.items():
        if t >= start or not all(t in hist for _, hist, _ in components):
            continue
        residual = power - sum(hist[t] for _, hist, _ in components)
        if residual < -100:
            continue
        d = datetime.fromtimestamp(t, tz)
        if (datetime.fromtimestamp(start, tz).date() - d.date()).days <= 7:
            days[(d.date(), d.hour, d.fold)].append(max(0.0, residual))
    hours = defaultdict(list)
    for (_, hour, _), values in days.items():
        if len(values) >= 10:
            hours[hour].append(mean(values))
    out = {}
    for t in range(now, stop, 300):
        hour = datetime.fromtimestamp(t, tz).hour
        if not hours[hour] or any(t not in future for _, _, future in components):
            continue
        group = dict(base=median(hours[hour]), heating=0.0, appliances=0.0)
        for k, _, future in components:
            group[k] += future[t]
        out[t] = group
    return out


async def breakdown(hass, shared, gate, load, readings, now, tz):
    from .dashboard import boundaries, power_means, snapshot

    start, _, stop = boundaries(now, tz)
    components = []
    warnings = []
    # Remove only verified heating with a corresponding active schedule.
    zones = [z for z in gate.zones if not z.closed and z.cfg.get("load") == load]
    for z in zones:
        if not z.armed or z.data.get("status") != "controlling":
            continue
        plan = {
            row["at"]: row["energy"] * 4000
            for row in z.data.get("schedule", [])
            if row.get("energy") is not None
        }
        if not plan or now // STEP * STEP not in plan:
            continue
        ledger = await z.work(z.db.relay_ledger, start - 8 * 86400, start)
        if len(ledger) < 240:
            continue
        past = {t: b["energy"] * 12000 for t, b in ledger.items()}
        future = {t + i: w for t, w in plan.items() for i in (0, 300, 600)}
        components.append(("heating", past, future))
    for item in getattr(shared, "appliances", []):
        entity = item["meter"]
        if entity == load or any(
            entity in (z.cfg.get("meter"), z.observer.ids.get("power")) for z in zones
        ):
            warnings.append("Meter overlap")
            continue
        history = await snapshot(
            hass, shared, "appliance_" + entity, (entity, now), power_means, entity, now, tz
        )
        if not history:
            warnings.append("Missing appliance history")
            continue
        schedule = scheduled(
            hass.states.get(item["start"]), tz, item["watts"], item["minutes"], now, stop
        )
        if not schedule:
            warnings.append("No scheduled start in forecast")
            continue
        components.append(
            (
                "appliances",
                {t: w for t, w in history.items() if w >= 0},
                {t: schedule.get(t, 0.0) for t in range(now, stop, 300)},
            )
        )
    split = decompose(readings, components, now, tz, start, stop)
    if components and len(split) < (stop - now) // 300:
        # Keep a scheduled charge even after the heating plan expires. Recompute
        # its own paired baseline with heating still present in ordinary use.
        appliances = [c for c in components if c[0] == "appliances"]
        if appliances and len(appliances) < len(components):
            fallback = decompose(readings, appliances, now, tz, start, stop)
            for t, values in fallback.items():
                split.setdefault(t, values)
            warnings.append("Heating included in other use for unmatched intervals")
        if len(split) < (stop - now) // 300:
            warnings.append("Whole-home fallback for unmatched intervals")
    return split, sorted(set(warnings))


def validate(hass, items, forbidden):
    from .house import compatible

    seen = set(forbidden)
    if len(items) > 3:
        raise ValueError("Choose up to three appliances.")
    for item in items:
        meter = item["meter"]
        start = hass.states.get(item["start"])
        if meter in seen or not compatible("load", hass.states.get(meter)):
            raise ValueError("Choose a separate power sensor for each appliance.")
        seen.add(meter)
        if not start or not (
            (
                start.domain == "input_datetime"
                and start.attributes.get("has_date")
                and start.attributes.get("has_time")
            )
            or start.domain == "datetime"
            or (start.domain == "sensor" and start.attributes.get("device_class") == "timestamp")
        ):
            raise ValueError("Choose a start with both a date and a time.")
        if not number(item["watts"], 1, 50000) or not number(item["minutes"], 1, 2880):
            raise ValueError("Use 1–50000 watts and 1–2880 minutes.")
