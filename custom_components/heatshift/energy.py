"""Local interval accounting. Missing prices and gaps never become free heating."""

from dataclasses import replace
from datetime import datetime

from .planner import base_for, discomfort


def rating(cfg, cal):
    if cfg.get("meter"):
        return "Circuit meter", cfg.get("rated_w", 0), 1
    if cfg.get("kind") != "heat_pump" and cfg.get("demand"):
        if cfg.get("rated_w") and cfg.get("demand_scale"):
            return "Manual estimate", cfg["rated_w"], cfg["demand_scale"]
        if cal:
            return (
                "Pulse estimate",
                cfg.get("rated_w") or cal["watts"],
                cfg.get("demand_scale") or cal["scale"],
            )
    return "Uncalibrated", 0, 1


def priced(model, cfg, cal):
    label, w, scale = rating(cfg, cal)
    expected = "meter" if label == "Circuit meter" else "demand"
    return replace(model, kw=w / 1000, scale=scale) if model.source == expected and w else model


def sample_watts(row, source):
    label, w, scale = source
    if label == "Circuit meter":
        return row.watts
    if w and row.demand is not None:
        return min(row.demand * scale, 1) * w
    return None


def interval(row, source, p, ledger=None):
    watts = sample_watts(row, source)
    energy = watts / 12000 if watts is not None else None
    block = ledger.get(row.ts) if ledger and source[0] != "Circuit meter" else None
    if block:
        energy = block["energy"]
    return dict(
        at=row.ts,
        probe=row.probe,
        target=row.target,
        air=row.air,
        price=row.price,
        energy=energy,
        cost=block["cost"]
        if block
        else energy * row.price / 100
        if energy is not None and row.price is not None
        else None,
        outside=5 if discomfort(row, p) > 0 else 0,
    )


def summary(rows, start, end):
    points = [r for r in rows if start <= r["at"] < end]

    def total(k):
        vals = [r[k] for r in points if r[k] is not None]
        return sum(vals) if vals else None

    expected = (end - start) / 300
    return dict(
        cost=total("cost"),
        energy=total("energy"),
        outside=total("outside"),
        coverage=100 * sum(r["cost"] is not None for r in points) / expected if expected else None,
        observed=len(points) * 5,
    )


def daily(rows, now, tz, source, p, ledger=None):
    midnight = int(
        datetime.fromtimestamp(now, tz)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )
    totals = summary(
        [interval(r, source, p, ledger) for r in rows if midnight <= r.ts < now], midnight, now
    )
    return {f"{k}_today": v for k, v in totals.items()}


def projection(m, state, slots, decision, pol, mode):
    baseline = state
    rows = []
    for i, (slot, target, next_state) in enumerate(
        zip(slots, decision.path, decision.states, strict=True)
    ):
        band = {}
        violation = discomfort(next_state, pol) > 0
        if decision.tier:
            air = next_state.air if pol.kind == "floor" else next_state.probe
            lo, hi = decision.floors[i], decision.ceilings[i]
            violation = violation or not lo <= air <= hi
            band = dict(room_min=lo, room_max=hi, room_temp=air, day_average=slot.day_average)

        base = base_for(pol, slot, mode)
        kwh = m.effort(state, target, slot.outside) * m.kw / 4 if m.kw else None
        off = bool(decision.paused and decision.paused[i])
        if decision.recovery_energy:
            kwh = decision.recovery_energy[i]
        phase = (
            "Coast"
            if off
            else "Charge"
            if target > base
            else "Setback"
            if target < base
            else "Maintain"
        )
        usual = m.effort(baseline, base, slot.outside) * m.kw / 4 if m.kw else None
        baseline = m.advance(baseline, base, slot.outside, slot.sun)
        state = next_state
        rows.append(
            dict(
                at=slot.ts,
                phase=phase,
                drying=slot.drying,
                returning=slot.returning,
                target=target,
                probe=round(state.probe, 2),
                air=round(state.air, 2) if state.air is not None else None,
                price=slot.price,
                energy=kwh,
                cost=kwh * slot.price / 100 if m.kw else None,
                baseline_cost=usual * slot.price / 100 if m.kw else None,
                baseline_target=base,
                away=(slot.away or mode == "away") and not slot.drying,
                baseline_probe=round(baseline.probe, 2),
                outside=15 if violation else 0,
                **band,
            )
        )
    totals = {"outside_forecast": sum(x["outside"] for x in rows)}
    if m.kw:
        for key in ("energy", "cost", "baseline_cost"):
            totals[key] = sum(x[key] for x in rows)
        totals["savings"] = totals["baseline_cost"] - totals["cost"]
    if decision.tier:
        totals.update(
            tier=decision.tier,
            room_min=decision.floors[0],
            room_max=decision.ceilings[0],
            recovery=decision.recovery,
            incremental=decision.incremental,
            net=totals["savings"] - decision.recovery,
            coolest=min(r["room_temp"] for r in rows),
            warmest=max(r["room_temp"] for r in rows),
            below_normal=sum(15 for r in rows if r["room_temp"] < pol.normal_min),
            charging=sum(
                15 for r in rows if r["phase"] == "Charge" and r["room_max"] > pol.normal_max
            ),
            day_average=slots[0].day_average,
        )
    return dict(schedule=rows, **totals)
