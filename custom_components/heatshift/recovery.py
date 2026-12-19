"""Non-actuating price-shift proposals. Compare through recovery, across midnight."""

from .planner import discomfort
from .thermal import STEP


def candidate(model, initial, slots, p, *, cal=None, previous=0.0, age=0, error=None):
    """The offline simulator may supply explicit per-quarter error assumptions."""
    wait = {"reason": "Waiting for validated runtime and comparable prices"}
    if not model.kw or (error is None and (not cal or not cal.valid)):
        return wait
    if cal and min(cal.duty[1:3]) < 0.01:
        return dict(reason="Waiting for evidence in both target directions")
    horizon = []
    errors = []
    for x in slots[:96]:
        if (
            (horizon and x.ts != horizon[-1].ts + STEP)
            or x.external
            or x.drying
            or x.away
            or x.guarded
            or x.setback
        ):
            break
        mae = (
            error
            if error is not None
            else cal.errors.get((p.base, int(x.outside // 5) * 5, "Inactive"))
        )
        if mae is None:
            break
        horizon.append(x)
        errors.append(mae * abs(x.price) / 100)
    n = max(4, p.minimum)
    if (
        len(horizon) < n + 4
        or discomfort(initial, p)
        or (p.air_low is not None and (initial.air is None or not model.room))
    ):
        return wait
    wait = {"reason": "No cycle clears comfort, recovery and cost checks"}
    if max(x.price for x in horizon) - min(x.price for x in horizon) < p.spread:
        return wait
    base = p.base

    def advance(s, x, target, duty, elapsed):
        u = (
            cal.predict(s, target, x, duty, elapsed, "Inactive")
            if cal
            else model.effort(s, target, x.outside)
        )
        return model.advance(s, target, x.outside, x.sun), u, u * model.kw * x.price / 400

    normal = []
    s = initial
    duty = previous
    for i, x in enumerate(horizon):
        s, duty, cost = advance(s, x, base, duty, age + i)
        normal.append((s, cost))
    best = wait
    # Compare buying early, coasting at a lower target, and combined cycles.
    low = min(p.targets(base))
    high = max(p.targets(base))
    for buy, coast in ((n, 0), (0, n), (n, n), (2 * n, 2 * n), (0, 2 * n), (n, 2 * n), (2 * n, 0)):
        if buy + coast + 4 > len(horizon) or (
            p.no_late_boost and any(x.hour == 23 for x in horizon[:buy])
        ):
            continue
        s = initial
        duty = previous
        gross = margin = 0.0
        path = []
        for i, x in enumerate(horizon):
            target = high if i < buy else low if i < buy + coast else base
            elapsed = i if i < buy else i - buy if i < buy + coast else i - buy - coast
            s, duty, cost = advance(s, x, target, duty, elapsed)
            if discomfort(s, p) or (p.air_low is not None and s.air is None):
                break
            ref, usual = normal[i]
            gross += usual - cost
            margin += errors[i]
            path.append(target)
            gap = ref.probe - s.probe
            air_gap = ref.air - s.air if s.air is not None else 0
            if (
                i + 1 < buy + coast + 4
                or max(abs(gap), abs(air_gap)) > 0.1
                or abs(s.trend - ref.trend) > 0.025
            ):
                continue
            # Reserve at least a full quarter of rated input per remaining 0.1 K
            # when no measured storage capacity is available. No credit for surplus.
            reserve = (
                max(0.0, gap, air_gap)
                * max(p.capacity, model.kw * 2.5)
                * max(0.0, max(y.price for y in horizon[i : i + 4]))
                / 100
            )
            net = gross - reserve - margin
            if net > max(p.mild_eur, best.get("net", 0)):
                best = dict(
                    reason="Recovery included",
                    target=path[0],
                    targets=path,
                    until=x.ts + STEP,
                    gross=gross,
                    reserve=reserve,
                    margin=margin,
                    net=net,
                )
            if max(abs(gap), abs(air_gap)) <= 0.02:
                break
    return best


def inspect(db, model, state, slots, policy, cal, source, observed, hold):
    """A second, isolated forecast. Never replace the selected plan or its energy."""
    ts = slots[0].ts
    ledger = db.relay_ledger(ts - 7200, ts)
    last = [ledger.get(t) for t in range(ts - STEP, ts, 300)]
    if not all(last):
        return dict(reason="Waiting for recent relay readings")
    age = 0
    for t in range(ts - 300, ts - 7201, -300):
        if ledger.get(t, {}).get("acknowledged") != observed:
            break
        age += 1
    prev = sum(b["seconds"] for b in last) / STEP
    if hold or observed != policy.base or policy.load_limit or source == "Unavailable":
        result = dict(reason="Waiting for normal operation")
    else:
        result = candidate(model, state, slots, policy, cal=cal, previous=prev, age=age / 3)
    if cal and cal.valid and source != "Unavailable":
        # Hypothetical steady target, with only known external heat carried forward.
        s = state
        series = []
        for i, x in enumerate(slots):
            heat = source if i == 0 else "Residual heat" if x.external else "Inactive"
            if heat != "Inactive" and heat not in cal.warmth:
                break
            prev = cal.predict(s, observed, x, prev, age / 3 + i, heat)
            s = cal.advance(model, s, observed, x, heat)
            series.append(dict(at=x.ts, probe=round(s.probe, 2), energy=prev * model.kw / 4))
        result["steady"] = series
    return result
