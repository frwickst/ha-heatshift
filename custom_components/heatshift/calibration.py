"""Identify a resistive circuit from repeated, demand-correlated power pulses."""

from bisect import bisect_right
from collections import Counter
from statistics import median

from .thermal import number


def edges(rows):
    prev = None
    for ts, watts in rows:
        watts = number(watts)
        if watts is None:
            prev = None
            continue
        if prev and 0 < ts - prev[0] <= 40 and 90 <= abs(watts - prev[1]) <= 30000:
            yield ts, watts - prev[1]
        prev = (ts, watts)


def pairs(changes, peak, end):
    rises = []
    matches = []
    pending = None
    for ts, delta in changes:
        if abs(abs(delta) - peak) > peak * 0.045:
            continue
        if delta > 0:
            pending = (ts, delta)
            if ts < end:
                rises.append(ts)
        elif pending:
            matches.append((pending[0], ts - pending[0], (pending[1] - delta) / 2))
            pending = None
    intervals = [b - a for a, b in zip(rises, rises[1:]) if 60 <= b - a <= 1800]
    if len(intervals) < 12:
        return
    freq, n = Counter(round(v / 10) * 10 for v in intervals).most_common(1)[0]
    if freq < 240 or n < max(5, len(intervals) * 0.12):
        return
    period = median(v for v in intervals if abs(v - freq) <= 15)
    return period, [(ts, d, w) for ts, d, w in matches if 20 <= d <= period - 10]


def identify(demand, meters):
    """Inputs in epoch seconds, percent and watts. Reserve last third for validation."""
    if len(demand) < 10:
        return None
    times = [x[0] for x in demand]

    def at(ts):
        i = bisect_right(times, ts) - 1
        if i < 0 or ts - times[i] > 10800:
            return None
        return number(demand[i][1], 0, 100)

    results = []
    for name, rows in meters.items():
        changes = list(edges(rows))
        if len(changes) < 70 or changes[-1][0] - changes[0][0] < 86400:
            continue
        end = changes[0][0] + (changes[-1][0] - changes[0][0]) * 2 / 3
        peaks = Counter(round(abs(d) / 20) * 20 for t, d in changes if t < end)
        for peak, n in peaks.most_common(24):
            if n < 15:
                continue
            pulses = pairs(changes, peak, end)
            if not pulses:
                continue
            period, items = pulses
            train = [(v, d, w) for t, d, w in items if t + d < end and (v := at(t)) is not None]
            test = [
                (at(t), d, w, at(t - 21600)) for t, d, w in items if t >= end and at(t) is not None
            ]
            slopes = [d / v for v, d, w in train if v >= 3]
            if len(slopes) < 24 or len(test) < 12:
                continue
            slope = median(slopes)
            for _ in range(2):
                valid = [(v, d, w) for v, d, w in train if v > 0 and abs(d - v * slope) <= 22]
                if len(valid) < max(20, len(train) * 0.52):
                    break
                slope = sum(v * d for v, d, w in valid) / sum(v * v for v, d, w in valid)
            else:
                scale = slope * 100 / period
                if not 0.85 <= scale <= 4 or len({round(v) for v, d, w in valid}) < 5:
                    continue
                watts = median(w for v, d, w in valid)
                hit = [w for v, d, w, _ in test if abs(v * slope - d) <= 22]
                placebo = sum(
                    lag is not None and abs(lag * slope - d) <= 22 for _, d, _, lag in test
                )
                if (
                    len(hit) < max(10, 0.5 * len(test), placebo + 0.22 * len(test))
                    or abs(median(hit) - watts) > 0.06 * watts
                ):
                    continue
                results.append(
                    dict(
                        meter=name,
                        watts=round(watts),
                        scale=round(scale, 3),
                        period=round(period),
                        train=len(valid),
                        hits=len(hit),
                        tested=len(test),
                        shifted=placebo,
                    )
                )
    if not results:
        return None
    results.sort(key=lambda x: x["train"], reverse=True)
    best = results[0]
    if any(
        abs(x["watts"] - best["watts"]) > best["watts"] * 0.08 and x["train"] > 0.5 * best["train"]
        for x in results
    ):
        return None
    return best


def from_recorder(hass, cfg, now):
    from datetime import datetime, timezone

    from homeassistant.components.recorder.history import get_significant_states

    from .inputs import power

    demand = cfg["demand"]
    rows = {key: [] for key in [demand, *cfg["phases"]]}
    for start in range(now - 5 * 86400, now, 21600):
        data = get_significant_states(
            hass,
            datetime.fromtimestamp(start, timezone.utc),
            datetime.fromtimestamp(start + 21600, timezone.utc),
            list(rows),
            significant_changes_only=False,
            include_start_time_state=False,
        )
        for key, states in data.items():
            for st in states:
                value = (
                    number(st.state, 0, 100)
                    if key == demand and st.attributes.get("unit_of_measurement") == "%"
                    else power(st)
                    if key != demand
                    else None
                )
                rows[key].append((st.last_updated.timestamp(), value))
    return identify(rows.pop(demand), rows)
