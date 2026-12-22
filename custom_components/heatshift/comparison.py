"""Matched estimates for HeatShift and a constant thermostat target."""

from collections import defaultdict
from dataclasses import asdict, astuple
from statistics import mean

from .thermal import STEP, Model, State


def forecast(m, initial, slots, pol, data):
    """Advance the static trajectory over the same quarters as the zone plan."""
    static = initial
    for row, slot in zip(data["schedule"], slots, strict=True):
        row["static_cost"] = m.effort(static, pol.base, slot.outside) * m.kw * slot.price / 400
        static = m.advance(static, pol.base, slot.outside, slot.sun)
    data["static_cost"] = sum(r["static_cost"] for r in data["schedule"])
    data["vs_static"] = data["static_cost"] - data["cost"]


def record(db, ts, tz, m, initial, slot, base, row, mode, off_state=None, execution=None):
    """Freeze each quarter's first recommendation once. Roll all strategies separately."""
    import json

    key = [base, mode]
    with db.connect() as conn:
        old = conn.execute("SELECT detail FROM comparisons WHERE ts=?", (ts - STEP,)).fetchone()
        prev = json.loads(old[0]) if old else {}
        states = prev["states"] if prev.get("key") == key else {}
        result = {
            "key": key,
            "states": {},
            "issued": execution,
            "model": asdict(m),
            "initial": astuple(initial),
            "base": base,
            "target": row["target"],
            "price": slot.price,
            "outside": slot.outside,
            "sun": slot.sun,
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
    groups = defaultdict(list)
    for ts, raw in saved:
        if ts % STEP or ts not in rows or (sample := rows.get(ts + 7200)) is None:
            continue
        d = json.loads(raw)
        if d.get("predicted") is not None:
            floor.append(abs(d["predicted"] - sample.probe))
            path = [rows.get(t) for t in range(ts, ts + 7200, 300)]
            if all(path):
                tag = "changed" if len({s.target for s in path}) > 1 else "steady"
                groups[tag].append((floor[-1], abs(rows[ts].probe - sample.probe)))
        if d.get("air_predicted") is not None and sample.air is not None:
            air.append(abs(d["air_predicted"] - sample.air))
    estimates = []
    for ts, row in pairs:
        parts = [ledger.get(t) for t in range(ts, ts + STEP, 300)]
        issued = row.get("issued")
        if (
            issued
            and issued["control"]
            and ts <= issued["at"] <= ts + 25
            and row.get("forecast_energy") is not None
            and all(
                p
                and p["supervised"]
                and p.get("acknowledged") is not None
                and abs(row["target"] - p["acknowledged"]) < 0.05
                for p in parts
            )
        ):
            estimates.append((row["forecast_energy"], sum(p["energy"] for p in parts)))
    return dict(
        by_target={
            k: dict(n=len(v), mae=mean(x for x, _ in v), flat=mean(y for _, y in v))
            for k, v in groups.items()
        },
        count=len(floor),
        probe=mean(floor) if floor else None,
        air=mean(air) if air else None,
        matched_minutes=15 * len(estimates),
        predicted=sum(x for x, _ in estimates),
        observed=sum(y for _, y in estimates),
    )


def cohort(target, outside, external):
    return (target, int(outside // 5) * 5, external)


def priced_blocks(t, row, ledger):
    """Three complete, priced blocks on the same tariff, or no comparison."""
    blocks = [ledger.get(t + i) for i in (0, 300, 600)]
    if not all(
        b
        and b.get("acknowledged") is not None
        and b.get("cost") is not None
        and b.get("price") == row["price"]
        for b in blocks
    ):
        return []
    return blocks


def controlled(row, blocks):
    return bool(
        blocks
        and row["issued"]["control"]
        and all(
            b.get("supervised")
            and b.get("requested") == row["target"]
            and abs(b["acknowledged"] - row["target"]) < 0.05
            for b in blocks
        )
    )


def audit(pairs, ledger, start, end, samples=()):
    """Replay the usual target only over uninterrupted, acknowledged runs.

    Keep errors from prior fixed-target quarters in the same conditions.
    Never net positive and negative errors to shrink the allowance.
    """
    measured = {s.ts: s for s in samples}
    refs = defaultdict(list)
    totals_by_condition = defaultdict(float)
    result = dict(
        minutes=0,
        advisory=0,
        unverified=0,
        missing=0,
        advisory_delta=0.0,
        actual=None,
        static=None,
        vs_static=None,
        evidence="Insufficient evidence",
    )
    prior = fixed = None
    actual = static = allowance = 0.0
    adjusted = incomplete = uncertain = False
    comparable = True
    count = 0
    for t, r in pairs:
        info = r.get("issued")
        within = start <= t and t + STEP <= end
        if within:
            count += 1
        if not info or not t <= info["at"] <= t + 25:
            if within:
                result["unverified"] += 15
            continue
        base = r["base"]
        k = cohort(base, r["outside"], info["external"])
        blocks = priced_blocks(t, r, ledger)
        valid = bool(blocks)
        same = valid and all(abs(b["acknowledged"] - base) < 0.05 for b in blocks)
        model = Model(**r["model"])
        initial = State(*r["initial"])
        if (
            within
            and not info["control"]
            and info["status"] not in ("learning", "advisory", "tariff")
        ):
            result["unverified"] += 15
        elif within and not info["control"]:
            result["advisory"] += 15
            result["advisory_delta"] += r["static"] - r["plan"]
        matched = controlled(r, blocks)
        if within and info["control"] and not matched:
            result["unverified"] += 15
        if matched and within:
            if prior != (t - STEP, base):
                if not comparable:
                    incomplete = True
                state = initial
            prior = t, base
            if abs(r["target"] - base) >= 0.05:
                adjusted = True
            static += model.effort(state, base, r["outside"]) * model.kw * r["price"] / 400
            state = model.advance(state, base, r["outside"], r["sun"])
            observed = measured.get(t + STEP)
            comparable = bool(
                same
                and observed
                and abs(state.probe - observed.probe) <= 0.15
                and (
                    state.air is None
                    or (observed.air is not None and abs(state.air - observed.air) <= 0.15)
                )
            )
            actual += sum(b["cost"] for b in blocks)
            result["minutes"] += 15
            # Looking up a new condition must not create an empty reference group.
            n_refs = len(refs.get(k, ()))
            if n_refs < 16 or k[2] == "Unavailable":
                uncertain = True
            else:
                allowance += totals_by_condition[k] / n_refs * abs(r["price"]) / 100
        if same:
            # One hour of unchanged operation before accepting reference samples.
            if fixed != (t - STEP, base):
                since = t
            fixed = t, base
            if t - since >= 3600:
                err = model.effort(initial, base, r["outside"]) * model.kw / 4 - sum(
                    b["energy"] for b in blocks
                )
                refs[k].append((err, err * r["price"] / 100))
                totals_by_condition[k] += abs(err)
    result["missing"] = max(0, (end // STEP - ((start + STEP - 1) // STEP) - count) * 15)
    result["reference"] = [
        dict(
            target=k[0],
            outside=k[1],
            external=k[2],
            quarters=len(v),
            bias=sum(x for x, _ in v),
            cost_bias=sum(y for _, y in v),
            mae=mean(abs(x) for x, _ in v),
        )
        for k, v in sorted(refs.items())
    ]
    if not result["advisory"]:
        result["advisory_delta"] = None
    if result["minutes"]:
        result.update(actual=actual, static=static, uncertainty=None if uncertain else allowance)
        if (
            adjusted
            and comparable
            and not incomplete
            and not uncertain
            and abs(static - actual) > allowance
        ):
            result.update(
                vs_static=static - actual,
                evidence="Estimated saving" if static > actual else "Estimated excess",
            )
    return result
