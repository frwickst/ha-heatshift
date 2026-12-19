"""Read-only relay metering. Timestamps are UTC seconds, power is in watts."""

from bisect import bisect_right
from statistics import median


def transitions(events):
    # Preserve outage boundaries. The first state is a baseline, never an edge.
    previous = None
    for stamp, active in events:
        if active is not None and previous is not None and active != previous:
            yield stamp, 1 if active else -1
        previous = active


def matches(events, meter, rated):
    """Match both ends of a cycle, allowing for lag and noisy, shared phases."""
    if not rated:
        return []
    edges = list(transitions(events))
    changes = [
        (t, w - p)
        for (s, p), (t, w) in zip(meter, meter[1:])
        if 0 < t - s <= 40 and p is not None and w is not None
    ]
    stamps = [t for t, _ in changes]

    def edge(t, sign):
        window = changes[bisect_right(stamps, t - 6) : bisect_right(stamps, t + 22)]
        # Multiple large changes can hide a coincident appliance.
        steps = [sign * d for _, d in window if abs(d) > rated * 0.22]
        if len(steps) == 1 and abs(steps[0] - rated) <= rated * 0.15:
            return steps[0]
        return None

    drops = [t for t, value in events if value is None]
    result = []
    for (a, up), (b, down) in zip(edges, edges[1:]):
        if up != 1 or down != -1 or b - a < 30 or b - a > 3600:
            continue
        if bisect_right(drops, b) != bisect_right(drops, a):
            continue
        start, stop = edge(a, up), edge(b, down)
        if start and stop and abs(start - stop) <= max(12, rated * 0.07):
            result.append((int(b), (start + stop) / 2))
    return result


def estimate(pairs, rated):
    """Reject isolated spikes and drift. Never change device settings."""
    recent = [(t, w) for t, w in pairs[-100:] if rated and abs(w - rated) <= rated * 0.15]
    values = [w for _, w in recent]
    if not values:
        return dict(pairs=0, confidence="Waiting for cycles", watts=None)
    mid = median(values)
    good = [(t, w) for t, w in recent if abs(w - mid) <= max(8, mid * 0.06)]
    n = len(good)
    reliable = n >= 8 and n >= len(values) * 0.8 and good[-1][0] - good[0][0] >= 3600
    return dict(
        pairs=n,
        confidence=("High" if n >= 24 else "Validated") if reliable else "Learning",
        watts=round(median(w for _, w in good)) if reliable else None,
    )


def blocks(events, start, end, samples, watts, controls, targets, stale=10800):
    """Integrate transitions exactly. Keep only complete trustworthy five-minute blocks.

    Each event holds timestamp and True/False/None. None marks unknown state.
    Controls maps block start to the commanded target for fully supervised blocks.
    """
    lookup = {s.ts: s for s in samples}
    stamps = [t for t, _ in events]
    last_heat = None
    last_active = None
    result = {}
    if not watts:
        return result
    for ts in range(start, end - 299, 300):
        stop = ts + 300
        i = bisect_right(stamps, ts) - 1
        j = bisect_right(stamps, stop - 1e-6)
        sample = lookup.get(ts)
        if i < 0:
            continue
        runs = []
        valid = True
        for k in range(i, j):
            stamp, active = events[k]
            left = max(ts, stamp)
            right = min(stop, stamps[k + 1] if k + 1 < len(events) else stop)
            if active is None or right - stamp > stale:
                valid = False
                last_heat = None
                last_active = None
                continue
            if active:
                last_heat = right
                last_active = stamp if last_active is None else last_active
                if right - last_active > stale:
                    valid = False
                if runs and runs[-1][1] == left:
                    runs[-1][1] = right
                else:
                    runs.append([left, right])
            else:
                last_active = None
        if not sample or not valid or last_heat is None:
            continue
        if not runs and ts - last_heat > (1800 if sample.demand else stale):
            continue
        seconds = sum(b - a for a, b in runs)
        energy = seconds * watts / 3600000
        target = controls.get(ts)
        # Allow a command at xx:00:12 time to reach the thermostat.
        actual = sample.target
        for t, value in reversed(targets):
            if t <= ts + 25:
                actual = value
                break
        supervised = (
            target is not None
            and actual is not None
            and abs(actual - target) < 0.05
            and not any(
                ts + 25 <= t < stop and (value is None or abs(value - target) >= 0.05)
                for t, value in targets
            )
        )
        stable = actual is not None and not any(
            ts + 25 <= t < stop and (value is None or abs(value - actual) >= 0.05)
            for t, value in targets
        )
        result[ts] = dict(
            acknowledged=actual if stable else None,
            requested=target,
            price=sample.price,
            seconds=seconds,
            runs=runs,
            watts=watts,
            energy=energy,
            cost=energy * sample.price / 100 if sample.price is not None else None,
            supervised=supervised,
        )
    return result


def compare(pairs, ledger):
    """Match the usual target to controlled, relay-priced quarters."""
    clean = []
    for stamp, row in pairs:
        parts = [ledger.get(t) for t in range(stamp, stamp + 900, 300)]
        if all(p and p["supervised"] and p["cost"] is not None for p in parts):
            clean.append((row["static"], sum(p["cost"] for p in parts)))
    if not clean:
        return {"minutes": 0}
    static, actual = map(sum, zip(*clean, strict=True))
    return dict(
        minutes=len(clean) * 15,
        static=static,
        actual=actual,
        vs_static=static - actual,
    )


def period(ledger, start, end):
    rows = [row for stamp, row in ledger.items() if start <= stamp < end]
    if not rows:
        return dict(minutes=0)
    priced = [row["cost"] for row in rows if row["cost"] is not None]
    return dict(
        minutes=5 * len(rows),
        runtime=sum(p["seconds"] for p in rows) / 60,
        energy=sum(p["energy"] for p in rows),
        cost=sum(priced) if priced else None,
        priced=5 * len(priced),
    )


def response(ledger, rows, low):
    """Fit delayed probe response from independent 30-minute observations.

    Learn a loss term from outside temperature and fit two successive heat
    inputs. Check the last quarter against persistence before publishing.
    """
    from .thermal import dot, regression

    samples = {s.ts: s for s in rows}
    pairs = []
    for t, b in samples.items():
        if t % 1800 or t + 1800 not in samples:
            continue
        span = range(t - 1800, t + 1800, 300)
        if any(s not in ledger or s not in samples for s in span):
            continue
        a = samples[t + 1800]
        if abs(a.probe - b.probe) > 3:
            continue
        energies = [ledger[s]["energy"] for s in span]
        pairs.append(
            (
                (1.0, (b.outside - b.probe) / 20, sum(energies[:6]), sum(energies[6:])),
                a.probe - b.probe,
            )
        )
    info = dict(windows=len(pairs))
    train = pairs[: len(pairs) * 3 // 4]
    check = pairs[len(train) :]
    if (
        len(train) < 72
        or sum(r[0][3] == 0 for r in train) < 8
        or sum(r[0][3] > 0.005 for r in train) < 12
    ):
        return info
    coeff = regression(train, [(-1, 1, 0.1), (0, 2, 0.1), (0, 10, 0.002), (0, 10, 0.002)])
    err = sum(abs(dot(v, coeff) - y) for v, y in check) / len(check)
    flat = sum(abs(y) for v, y in check) / len(check)
    info.update(error=err, unchanged=flat)
    gain = sum(coeff[2:])
    if err >= flat or err > 0.4 or gain < 0.02:
        return info
    info.update(gain=gain, delayed=coeff[2] / gain * 100)
    latest = rows[-1]
    recent = range(latest.ts - 1800, latest.ts, 300)
    if not all(t in ledger for t in recent):
        return info
    last = sum(ledger[t]["energy"] for t in recent)
    temp = latest.probe
    loss = dot((1.0, (latest.outside - temp) / 20.0, 0.0, 0.0), coeff)
    info.update(
        cooling=max(0.0, -2 * loss), carry=last * coeff[2], reserve=max(0.0, (temp - low) / gain)
    )
    if temp <= low:
        info["limit"] = 0
        return info
    for minutes in range(30, 121, 30):
        temp += dot((1.0, (latest.outside - temp) / 20.0, last, 0.0), coeff)
        last = 0.0
        if temp <= low:
            info["limit"] = minutes
            break
    return info


def signals(climates, settings, powers, nominal):
    """Only trust agreeing relay and (when present) synthetic power states.

    Zigbee siblings may be written a fraction of a second apart. Coalesce
    these at the climate timestamp. Missing states break a run.
    """
    readings = sorted(
        [(t, 0, v) for t, v in climates]
        + [(t, 1, v) for t, v in settings]
        + [(t, 2, v) for t, v in powers],
        key=lambda item: item[0],
    )
    result = []
    values = [None, nominal, None]
    i = 0
    while i < len(readings):
        stamp = readings[i][0]
        while i < len(readings) and readings[i][0] - stamp <= 1:
            t, k, v = readings[i]
            if k == 0:
                stamp = t
            values[k] = v
            i += 1
        active, rated, watts = values
        if not rated or rated < 10 or abs(rated - nominal) > nominal * 0.15:
            active = None
        if powers and (
            watts is None or abs(watts - (rated if active else 0)) > max(2, nominal * 0.15)
        ):
            active = None
        result.append((stamp, active))
    return result
