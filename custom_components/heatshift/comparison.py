"""Matched estimates for HeatShift and a constant thermostat target."""

from datetime import datetime

from .thermal import STEP


def forecast(m, initial, slots, pol, data):
    """Advance the static trajectory over the same quarters as the zone plan."""
    static = initial
    for row, slot in zip(data["schedule"], slots, strict=True):
        row["static_cost"] = m.effort(static, pol.base) * m.kw * slot.price / 400
        static = m.advance(static, pol.base, slot.outside, slot.sun)
    data["static_cost"] = sum(r["static_cost"] for r in data["schedule"])
    data["vs_static"] = data["static_cost"] - data["cost"]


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
    out = {name + "_cost": sum(r[name] for _, r in pairs) for name in ("static", "plan")}
    return dict(
        **out,
        comparison_minutes=15 * len(pairs),
        vs_static=out["static_cost"] - out["plan_cost"],
    )
