"""Compare progressively cooler room-air plans in euros, including delayed recovery."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor

from .planner import Decision, base_for, simulate


def room(s, p):
    return s.air if p.kind == "floor" else s.probe


def limits(p):
    return (p.air_low, p.air_high) if p.kind == "floor" else (p.low, p.high)


def readiness(p, model, obs):
    lo, hi = limits(p)
    if lo is None or hi is None or room(obs, p) is None or (p.kind == "floor" and not model.room):
        return "savings needs room air"
    if not lo <= p.ideal <= hi:
        return "check air limits for savings"
    if p.kind != "floor":
        lower = max(lo, p.normal_min)
        upper = min(hi, p.normal_max)
        if ceil((lower - p.base) / p.step - 1e-6) > floor((upper - p.base) / p.step + 1e-6):
            return "check air limits for savings"
    if not model.kw or model.source not in ("meter", "demand"):
        return "savings needs calibrated power"
    return ""


@dataclass(frozen=True, slots=True)
class Candidate:
    path: tuple
    states: tuple
    effort: float
    cost: float
    recovery: float
    violation: float
    score: float
    floors: tuple
    ceilings: tuple

    def euros(self, kw):
        return self.cost * kw / 100 + self.recovery


def review_required(p, obs, decision):
    """Check actual air, absolute limits and persistent infeasible forecasts."""
    lo, hi = limits(p)
    lower = max(lo, p.deep_min)
    upper = min(hi, p.boost_max)
    if not lower <= room(obs, p) <= upper:
        return True
    for i, state in enumerate(decision.states):
        t = room(state, p)
        if not lower <= t <= upper:
            return True
        if i >= 7 and not decision.floors[i] - 0.25 <= t <= decision.ceilings[i] + 0.25:
            return True
    return False


def optimize(m, initial, slots, p, previous, hold):
    error = readiness(p, m, initial)
    if error:
        raise ValueError(error)
    bases = tuple(base_for(p, x, "savings") for x in slots)
    ref, base_u, base_cost = simulate(m, initial, slots, bases)
    low, high = limits(p)
    normal = max(low, p.normal_min)
    top = min(high, p.normal_max)
    rates = [x.price for x in slots]
    shifting = max(rates) - min(rates) >= p.spread and max(rates) > min(rates)
    avg = sum(rates) / len(rates)
    mean = [x.day_average if x.day_average is not None else avg for x in slots]
    peaks = [
        shifting and not x.drying and not x.returning and x.price > v + p.peak_margin
        for x, v in zip(slots, mean, strict=True)
    ]
    # Only buy extra heat in advance of a more expensive interval.
    charge = [
        shifting
        and not (
            x.external
            or x.returning
            or x.away
            or x.setback
            or x.guarded
            or p.no_late_boost
            and x.hour == 23
        )
        and max(rates[i + 1 :], default=x.price) - x.price >= max(0.01, p.spread)
        for i, x in enumerate(slots)
    ]
    last = slots[-1]
    # Compare four hours of identical recovery targets. Do not book a credit
    # for surplus heat, or price unseen future intervals as if they were free.
    recovery_rate = max(0, last.price, avg)

    def tail(s):
        energy = 0.0
        for _ in range(16):
            energy += m.effort(s, p.base, last.outside) * m.kw / 4
            s = m.advance(s, p.base, last.outside, last.sun)
        return energy, s

    base_tail, base_end = tail(ref[-1])

    def reserve(s):
        kwh, end = tail(s)
        residual = max(0, base_end.probe - end.probe)
        # When available, use calibrated slab capacity to value residual heat.
        remaining = residual * p.capacity if p.capacity else 0
        return max(0, kwh - base_tail + remaining) * recovery_rate / 100

    def target_bounds(lo, hi):
        a = ceil((lo - p.base) / p.step - 1e-6)
        b = floor((hi - p.base) / p.step + 1e-6)
        return round(p.base + a * p.step, 3), round(p.base + b * p.step, 3)

    def search(minimum, store):
        # After a spike, immediately request normal targets and allow room
        # temperature to catch up over the following two hours.
        def floor_at(i):
            lag = next((j for j in range(min(i, 8) + 1) if peaks[i - j]), 8)
            return normal - (normal - max(low, minimum)) * (1 - lag / 8)

        floors = tuple(floor_at(i) for i in range(len(peaks)))
        ceilings = []
        active = False
        for i in range(len(slots)):
            active = store and (charge[i] or (active and rates[i] >= mean[i]))
            ceilings.append(min(high, p.boost_max) if active else top)
        # Retain low-cost trajectories at distinct stored temperatures, including
        # expensive-to-reach warm states that can pay off several hours later.
        beam = [(0.0, 0.0, initial, previous if previous is not None else p.base, hold, ())]
        for i, x in enumerate(slots):
            lo, hi = floors[i], ceilings[i]
            base = bases[i]
            legal = (
                target_bounds(p.low, p.high)
                if p.kind == "floor"
                else target_bounds(lo if peaks[i] else normal, hi)
            )
            a, b = legal
            if a > b:
                raise ValueError("No compatible target within the room limits")
            neutral = min(b, max(a, base))
            desired = (
                neutral
                if p.kind == "floor"
                else min(b, max(a, round(p.base + round((p.ideal - p.base) / p.step) * p.step, 3)))
            )
            actions = {neutral, desired}
            if shifting:
                if p.kind != "floor":
                    actions.update(
                        v
                        for v in (target_bounds(p.mild_min, hi)[0], target_bounds(normal, hi)[0])
                        if a <= v <= b
                    )
                actions.update([a, max(a, round(neutral - p.step, 3))])
                if store and charge[i]:
                    actions.update([b, min(b, round(neutral + p.step, 3))])
            if not (store and charge[i]):
                actions = {v for v in actions if v <= base} or {neutral}
            nxt = {}
            for score, breach, s, prior, left, path in beam:
                air = room(s, p)
                too_cold = air < lo or s.probe < p.low
                too_hot = air >= hi or s.probe >= p.high
                late = p.no_late_boost and x.hour == 23
                if too_hot:
                    choices = (a,)
                elif too_cold:
                    choices = (neutral if late else b,)
                elif not peaks[i] and air < normal:
                    choices = (neutral,)
                elif x.guarded:
                    choices = (a,)
                elif x.drying:
                    choices = (neutral,)
                elif (
                    left
                    and a <= prior <= b
                    and not (prior > base and (x.external or late or x.away or x.setback))
                ):
                    choices = (prior,)
                elif x.returning:
                    choices = (neutral,)
                else:
                    choices = sorted(actions)
                for target in choices:
                    if late and target > base:
                        target = base
                    state = m.advance(s, target, x.outside, x.sun)
                    t = room(state, p)
                    violation = max(0, lo - t, t - hi)
                    if p.kind == "floor":
                        violation += max(0, p.low - state.probe, state.probe - p.high)
                    # Penalize time outside the chosen envelope before comparing
                    # prices. A small preference for 21 C breaks near ties.
                    v = breach + violation**2
                    cost = (
                        score
                        + x.price * m.kw * m.effort(s, target, x.outside) / 4
                        + 0.015 * (t - p.ideal) ** 2
                        + 0.02 * abs(prior - target)
                    )
                    wait = max(0, left - 1) if target == prior else p.minimum - 1
                    key = (
                        round(state.probe * 4),
                        round(t * 5),
                        round(state.trend * 6),
                        target,
                        wait,
                    )
                    node = (cost, v, state, target, wait, path + (target,))
                    if key not in nxt or (v, cost) < (nxt[key][1], nxt[key][0]):
                        nxt[key] = node
            ranked = sorted(nxt.values(), key=lambda z: (z[1], z[0]))
            diverse = {}
            for n in ranked:
                diverse.setdefault((round(n[2].probe * 2), round(room(n[2], p) * 2)), n)
            beam = ranked[:10] + [n for n in list(diverse.values())[:10] if n not in ranked[:10]]

        def final(node):
            cost, v, state, *_ = node
            return v, cost + 100 * reserve(state)

        winner = min(beam, key=final)
        score, breach, s, _, _, path = winner
        states, u, cost = simulate(m, initial, slots, path)
        extra = reserve(s)
        return Candidate(
            path, states, u, cost, extra, breach, score + extra * 100, floors, tuple(ceilings)
        )

    def best(minimum):
        ordinary = search(minimum, False)
        if not any(charge):
            return ordinary
        warm = search(minimum, True)
        if (
            warm.euros(m.kw) < base_cost * m.kw / 100
            and warm.violation <= ordinary.violation + 1e-8
            and warm.euros(m.kw) < ordinary.euros(m.kw) - 0.0001
            and warm.score < ordinary.score
        ):
            return warm
        return ordinary

    choice = best(normal)
    tier = "normal"
    incremental = 0.0
    if any(peaks):
        mild = None
        for name, minimum, threshold in (
            ("mild", p.mild_min, p.mild_eur),
            ("deep", p.deep_min, p.deep_eur),
        ):
            if max(low, minimum) >= normal or (
                mild is not None and max(low, minimum) >= max(low, p.mild_min)
            ):
                continue
            candidate = best(minimum)
            warmer = choice if mild is None else min((choice, mild), key=lambda c: c.euros(m.kw))
            delta = warmer.euros(m.kw) - candidate.euros(m.kw)
            if name == "mild":
                mild = candidate
            # A colder tier must pay for its own additional loss of comfort.
            if (
                min(room(s, p) for s in candidate.states)
                < (normal if name == "mild" else max(low, p.mild_min))
                and delta > 0
                and delta >= threshold
                and candidate.violation <= 1e-8
                and base_cost * m.kw / 100 - candidate.euros(m.kw) >= threshold
            ):
                choice = candidate
                tier = name
                incremental = delta
    # Always include the existing schedule as a candidate if it meets
    # normal comfort. Prevent optimization artefacts from creating extra cost.
    if (
        not hold
        and not slots[0].guarded
        and choice.euros(m.kw) >= base_cost * m.kw / 100
        and all(
            normal <= room(x, p) <= top
            and p.low <= x.probe <= p.high
            and (p.kind == "floor" or normal <= target <= top)
            for x, target in zip(ref, bases, strict=True)
        )
    ):
        choice = Candidate(
            bases, ref, base_u, base_cost, 0, 0, 0, (normal,) * len(slots), (top,) * len(slots)
        )
        tier = "normal"
        incremental = 0.0
    target = choice.path[0]
    air = room(initial, p)
    reason = (
        "comfort limit"
        if air < choice.floors[0]
        or air >= choice.ceilings[0]
        or not p.low <= initial.probe <= p.high
        else "power limit"
        if slots[0].guarded
        else "floor drying"
        if slots[0].drying
        else "return heating"
        if slots[0].returning and target == bases[0]
        else "away"
        if slots[0].away and target == bases[0]
        else "night"
        if slots[0].setback and target == bases[0]
        else "preheating"
        if target > bases[0]
        else "using stored heat"
        if target < bases[0]
        else "maintaining"
    )
    return Decision(
        target,
        reason,
        choice.path,
        choice.states,
        choice.effort,
        base_u,
        choice.cost,
        base_cost,
        None,
        tier,
        choice.floors,
        choice.recovery,
        incremental,
        choice.ceilings,
    )
