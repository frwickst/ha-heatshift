"""Common price and time bases for the three heating strategies."""

from datetime import datetime, timedelta
from functools import lru_cache

from .thermal import STEP


@lru_cache(maxsize=32)
def windows(values):
    """Match the four plus four rolling one-hour windows, with earliest ties."""
    ticks = [round(v * 1_000_000) for v in values]

    def best(n, sign, blocked=()):
        previous = [(0, ())] * (n + 1)
        for _ in range(4):
            layer = [None]
            for stop in range(1, n + 1):
                choice = layer[-1]
                i = stop - 4
                if i >= 0 and previous[i] is not None and all(abs(i - j) >= 4 for j in blocked):
                    cost, starts = previous[i]
                    candidate = (cost + sign * sum(ticks[i:stop]), starts + (i,))
                    if choice is None or candidate < choice:
                        choice = candidate
                layer.append(choice)
            previous = layer
        if not previous[-1]:
            raise ValueError("Incomplete day")
        return previous[-1][1]

    cheap = best(len(ticks) - 4, 1)
    return cheap + best(len(ticks), -1, cheap)


def offsets(quotes, tz):
    """Only rank a complete local day. Missing prices never become cheap hours."""
    result = {}
    days = {datetime.fromtimestamp(t, tz).date() for t in quotes}
    for day in days:
        start = datetime.combine(day, datetime.min.time(), tz)
        stamps = range(int(start.timestamp()), int((start + timedelta(days=1)).timestamp()), STEP)
        if not all(t in quotes and quotes[t] is not None for t in stamps):
            continue
        result.update(dict.fromkeys(stamps, 0.0))
        for k, i in enumerate(windows(tuple(quotes[t] for t in stamps))):
            for t in stamps[i : i + 4]:
                result[t] = 1.5 if k < 4 else -1.0
    return result


def forecast(m, initial, slots, pol, data, timing):
    """Three independent trajectories over the exact same published intervals."""
    static = timed = initial
    complete = True
    for row, slot in zip(data["schedule"], slots, strict=True):
        row["static_cost"] = m.effort(static, pol.base) * m.kw * slot.price / 400
        static = m.advance(static, pol.base, slot.outside, slot.sun)
        complete = complete and slot.ts in timing
        if complete:
            target = pol.base + timing[slot.ts]
            row["timed_target"] = target
            row["timed_cost"] = m.effort(timed, target) * m.kw * slot.price / 400
            timed = m.advance(timed, target, slot.outside, slot.sun)
    data["static_cost"] = sum(r["static_cost"] for r in data["schedule"])
    data["vs_static"] = data["static_cost"] - data["cost"]
    if complete:
        data["timed_cost"] = sum(r["timed_cost"] for r in data["schedule"])
        data["vs_timed"] = data["timed_cost"] - data["cost"]


def record(db, ts, tz, m, initial, slot, base, row, mode, off_state=None):
    """Freeze each quarter's first recommendation once. Roll all strategies separately."""
    import json
    from dataclasses import astuple

    from .thermal import State

    day = datetime.fromtimestamp(ts, tz).date().isoformat()
    key = [day, base, mode]
    with db.connect() as conn:
        old = conn.execute("SELECT detail FROM comparisons WHERE ts=?", (ts - STEP,)).fetchone()
        prev = json.loads(old[0]) if old else {}
        states = prev["states"] if prev.get("key") == key else {}
        result = {"key": key, "states": {}}
        for name, target in (
            ("static", base),
            ("timed", row["timed_target"]),
            ("plan", row["target"]),
        ):
            s = State(*states[name]) if name in states else initial
            off = name == "plan" and off_state is not None
            result[name] = 0.0 if off else m.effort(s, target) * m.kw * slot.price / 400
            next_state = off_state if off else m.advance(s, target, slot.outside, slot.sun)
            result["states"][name] = astuple(next_state)
        conn.execute(
            "INSERT OR IGNORE INTO comparisons VALUES (?,?)",
            (ts, json.dumps(result, allow_nan=False)),
        )


def recorded(db, start, end):
    import json

    with db.connect() as conn:
        pairs = conn.execute(
            """SELECT ts,detail FROM comparisons WHERE ts>=? AND ts+900<=?
        AND ts>coalesce((SELECT CAST(value AS INTEGER) FROM record WHERE name='since'),0)
        ORDER BY ts""",
            (start, end),
        ).fetchall()
    return [(t, json.loads(d)) for t, d in pairs]


def totals(pairs):
    if not pairs:
        return {"comparison_minutes": 0}
    out = {name + "_cost": sum(r[name] for _, r in pairs) for name in ("static", "timed", "plan")}
    return dict(
        **out,
        comparison_minutes=15 * len(pairs),
        vs_static=out["static_cost"] - out["plan_cost"],
        vs_timed=out["timed_cost"] - out["plan_cost"],
    )
