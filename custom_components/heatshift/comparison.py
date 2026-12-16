"""Matched estimates for HeatShift and a constant thermostat target."""

from datetime import datetime

from .thermal import STEP


def forecast(m, initial, slots, pol, data):
    """Advance the static trajectory over the same quarters as the zone plan."""
    static = initial
    for row, slot in zip(data["schedule"], slots, strict=True):
        row["static_cost"] = m.effort(static, pol.base, slot.outside) * m.kw * slot.price / 400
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
        result = {
            "key": key,
            "states": {},
            "forecast_energy": row.get("energy"),
            "forecast_cost": row.get("cost"),
        }
        for name, target in (
            ("static", base),
            ("plan", row["target"]),
        ):
            s = State(*states[name]) if name in states else initial
            off = name == "plan" and off_state is not None
            result[name] = (
                0.0 if off else m.effort(s, target, slot.outside) * m.kw * slot.price / 400
            )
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


def forecast_check(db, now, hours=24):
    """Match saved predictions to later samples and fully supervised relay quarters."""
    import json
    from statistics import mean

    start = now - hours * 3600
    rows = {s.ts: s for s in db.samples(now, 2)}
    ledger = db.relay_ledger(start, now)
    pairs = recorded(db, start, now)
    with db.connect() as conn:
        saved = conn.execute(
            "SELECT ts,detail FROM decisions WHERE ts BETWEEN ? AND ?", (start, now - 7200)
        ).fetchall()
    floor, air = [], []
    for ts, raw in saved:
        if ts % STEP or ts not in rows or (sample := rows.get(ts + 7200)) is None:
            continue
        d = json.loads(raw)
        if d.get("predicted") is not None:
            floor.append(abs(d["predicted"] - sample.probe))
        if d.get("air_predicted") is not None and sample.air is not None:
            air.append(abs(d["air_predicted"] - sample.air))
    estimates = []
    for ts, row in pairs:
        parts = [ledger.get(t) for t in range(ts, ts + STEP, 300)]
        if row.get("forecast_energy") is not None and all(p and p["supervised"] for p in parts):
            estimates.append((row["forecast_energy"], sum(p["energy"] for p in parts)))
    return dict(
        count=len(floor),
        probe=mean(floor) if floor else None,
        air=mean(air) if air else None,
        matched_minutes=15 * len(estimates),
        predicted=sum(x for x, _ in estimates),
        observed=sum(y for _, y in estimates),
    )
