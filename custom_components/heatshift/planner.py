"""Rolling, bounded quarter-hour planning with explicit, separate comfort ranges."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from .const import SAVINGS
from .thermal import STEP, Model, State, number

MODES = (
    "learning",
    "advisory",
    "comfort",
    "balanced",
    "economy",
    "savings",
    "away",
    "manual",
    "tariff",
)
ACTIVE = ("comfort", "balanced", "economy", "savings", "away")


@dataclass(frozen=True)
class Policy:
    low: float
    base: float
    high: float
    step: float = 0.5
    air_low: float | None = None
    air_high: float | None = None
    spread: float = 3.0  # cents/kWh
    rated_w: float = 0.0
    load_limit: float = 0.0
    away_drop: float = 1.0
    capacity: float = 0.0  # calibrated kWh/K, probe equivalent
    no_late_boost: bool = True
    minimum: int = 4  # quarters between discretionary switches

    kind: str = "room"
    ideal: float = SAVINGS["ideal"]
    normal_min: float = SAVINGS["normal_min"]
    normal_max: float = SAVINGS["normal_max"]
    mild_min: float = SAVINGS["mild_min"]
    deep_min: float = SAVINGS["deep_min"]
    boost_max: float = SAVINGS["boost_max"]
    mild_eur: float = SAVINGS["mild_eur"]
    deep_eur: float = SAVINGS["deep_eur"]
    peak_margin: float = SAVINGS["peak_margin"]

    def valid(self):
        return (
            17
            <= self.deep_min
            <= self.mild_min
            <= self.normal_min
            < self.ideal
            < self.normal_max
            <= self.boost_max
            <= 30
            and 0 <= self.mild_eur <= self.deep_eur <= 100
            and 0 <= self.peak_margin <= 100
            and 0 < self.step <= 5
            and self.low < self.base < self.high
            and self.low <= self.base - self.step + 1e-6
            and self.base + self.step <= self.high + 1e-6
            and (
                self.air_low is None
                and self.air_high is None
                or self.air_low is not None
                and self.air_high is not None
                and self.air_low < self.air_high
            )
            and self.spread >= 0
            and self.minimum >= 1
        )

    def targets(self, base):
        steps = int(round((base - self.base) / self.step))
        delta = max(1, int(round(1 / self.step)))
        upper = max(1, int(round(1.5 / self.step)))
        return sorted(
            {
                round(self.base + i * self.step, 3)
                for i in (steps, steps - delta, steps - 1, steps + 1, steps + upper)
                if self.low - 1e-6 <= self.base + i * self.step <= self.high + 1e-6
            }
        )


@dataclass(frozen=True, slots=True)
class Slot:
    ts: int
    price: float
    outside: float
    hour: int
    sun: float = 0.0
    away: bool = False
    guarded: bool = False
    setback: float = 0.0
    day_average: float | None = None
    external: bool = False
    drying: bool = False
    returning: bool = False
    away_drop: float | None = None


def epoch(text):
    if not isinstance(text, (datetime, str)):
        return None
    try:
        dt = datetime.fromisoformat(text) if isinstance(text, str) else text
        if dt.tzinfo is not None:
            return int(dt.timestamp())
    except (ValueError, OverflowError, OSError):
        pass
    return None


def prices(attrs, unit, fee=0.0):
    """Expand actual timestamped intervals. Missing or conflicting quotes stay absent."""
    factor = {
        "€/kwh": 100,
        "eur/kwh": 100,
        "eur/mwh": 0.1,
        "€/mwh": 0.1,
        "c/kwh": 1,
        "¢/kwh": 1,
        "ct/kwh": 1,
        "snt/kwh": 1,
    }.get(str(unit).lower().replace(" ", ""))
    if factor is None:
        return {}
    result = {}
    for key in ("raw_today", "raw_tomorrow"):
        if not isinstance(attrs.get(key), (list, tuple)):
            continue
        for item in attrs[key]:
            if not isinstance(item, dict):
                continue
            start = epoch(item.get("start"))
            end = epoch(item.get("end"))
            value = number(item.get("value"))
            if None in (start, end, value) or start % STEP or end - start not in (900, 1800, 3600):
                continue
            for t in range(start, end, STEP):
                amount = round(factor * value + fee, 6)
                result[t] = amount if result.get(t, amount) == amount else None
    return {t: v for t, v in result.items() if v is not None}


FORECAST_QUARTERS = 48 * 3600 // STEP


def make_slots(
    start,
    quotes,
    outside,
    tz,
    forecast=None,
    away=False,
    guard=False,
    limit_slots=FORECAST_QUARTERS,
):
    slots = []
    days = {}
    for stamp, price in quotes.items():
        if price is not None:
            days.setdefault(datetime.fromtimestamp(stamp, tz).date(), []).append(price)
    averages = {day: sum(series) / len(series) for day, series in days.items()}
    conditions = sorted((ts, o, s) for ts, (o, s) in (forecast or {}).items() if o is not None)
    for i in range(limit_slots):
        t = start + i * STEP
        if quotes.get(t) is None:
            break
        temp, sun = outside, 0.0
        for ts, o, s in conditions:
            if ts <= t < ts + 3600:
                temp, sun = o, s
                break
        slots.append(
            Slot(
                t,
                quotes[t],
                temp,
                datetime.fromtimestamp(t, tz).hour,
                sun,
                away,
                guard and i == 0,
                day_average=averages[datetime.fromtimestamp(t, tz).date()],
            )
        )
    return slots


@dataclass(frozen=True)
class Decision:
    target: float
    reason: str
    path: tuple
    states: tuple
    effort: float
    baseline_effort: float
    cost: float
    baseline_cost: float
    coast_minutes: int | None
    tier: str | None = None
    floors: tuple = ()
    recovery: float = 0
    incremental: float = 0
    ceilings: tuple = ()
    paused: tuple = ()
    recovery_energy: tuple = ()


def discomfort(s, p):
    d = max(0, p.low - s.probe, s.probe - p.high)
    if s.air is not None and p.air_low is not None:
        d += max(0, p.air_low - s.air, s.air - p.air_high)
    return d


def base_for(p, slot, mode):
    if slot.drying:
        return p.base
    if mode == "away" or slot.away or slot.setback:
        drop = slot.setback
        if mode == "away" or slot.away:
            drop = p.away_drop if mode == "away" or slot.away_drop is None else slot.away_drop
        n = min(
            math.floor((p.base - p.low) / p.step + 1e-6),
            round(drop / p.step),
        )
        return round(p.base - n * p.step, 3)
    return p.base


def simulate(m, initial, slots, targets):
    s = initial
    effort = cost = 0.0
    states = []
    for slot, target in zip(slots, targets, strict=True):
        u = m.effort(s, target, slot.outside) * 0.25
        effort += u
        cost += slot.price * u
        s = m.advance(s, target, slot.outside, slot.sun)
        states.append(s)
    return tuple(states), effort, cost


def plan(
    m: Model, initial: State, slots: list[Slot], p: Policy, mode="balanced", previous=None, hold=0
):
    """Beam search. Cost unit is cents per kW of nominal load.

    Charge for leaving the building colder at the horizon. Keep normal targets
    when savings are too small. Lower bounds take precedence over a peak cap.
    """
    if not slots or not p.valid() or mode not in MODES:
        raise ValueError("Invalid horizon or policy")
    if mode == "savings":
        from .savings import optimize

        return optimize(m, initial, slots, p, previous, hold)
    bases = tuple(base_for(p, x, mode) for x in slots)
    baseline, base_u, base_cost = simulate(m, initial, slots, bases)
    values = [x.price for x in slots]
    spread = max(values) - min(values)
    strength = {"comfort": 0.45, "economy": 1.6}.get(mode, 1.0)
    varying = spread >= p.spread and mode not in ("manual", "learning")
    # Keep one representative for each temperature, trend, target and hold bucket.
    beam = [(0.0, initial, previous if previous is not None else p.base, hold, ())]
    locked = 0
    for i, slot in enumerate(slots):
        nxt = {}
        base = bases[i]
        actions = p.targets(base)
        future = max(values[i + 1 : i + 25], default=slot.price)
        later = min(values[i + 1 : i + 25], default=slot.price)
        for score, s, last, left, path in beam:
            cold = s.probe < p.low or (
                s.air is not None and p.air_low is not None and s.air < p.air_low
            )
            hot = s.probe > p.high or (
                s.air is not None and p.air_high is not None and s.air > p.air_high
            )
            if hot and cold:
                allowed = [base]
            elif hot:
                allowed = [min(actions)]
            elif cold:
                allowed = [base if p.no_late_boost and slot.hour == 23 else max(actions)]
            elif slot.guarded:
                allowed = [min(actions)]
            elif slot.drying:
                allowed = [base]
            elif (
                left > 0
                and last in actions
                and not (
                    last > base
                    and (
                        slot.external
                        or slot.away
                        or slot.setback
                        or p.no_late_boost
                        and slot.hour == 23
                    )
                )
            ):
                allowed = [last]
            elif slot.returning:
                allowed = [base]
            else:
                allowed = [base]
                if varying:
                    allowed = [
                        a
                        for a in actions
                        if (
                            a == base
                            or a < base
                            and slot.price - later >= p.spread * 0.20
                            or a > base
                            and future - slot.price >= p.spread * 0.5
                            and not slot.external
                            and not slot.away
                            and not slot.setback
                            and mode != "away"
                            and not (p.no_late_boost and slot.hour == 23)
                        )
                    ]
            # Only the initial forced decisions are committed. A hold or safety
            # override must never waive recovery checks for the rest of the day.
            if i == locked and len(allowed) == 1 and (left or cold or hot or slot.guarded):
                locked += 1
            for action in allowed:
                state = m.advance(s, action, slot.outside, slot.sun)
                penalty = discomfort(state, p)
                # Value every predicted interval at its actual tariff, including negatives.
                energy = m.effort(s, action, slot.outside) * 0.25
                relative = slot.price
                cost = (
                    score
                    + strength * relative * energy * (m.kw or 1.0)
                    + 0.055 * abs(action - last)
                    + 0.014 * (action - base) ** 2
                )
                cost += 400 * penalty**2 + 0.052 * (state.probe - base) ** 2
                if state.air is not None and p.air_low is not None:
                    cost += 0.14 * (state.air - (p.air_low + p.air_high) / 2) ** 2
                wait = max(0, left - 1) if action == last else p.minimum - 1
                key = (
                    round(state.probe * 5),
                    round(state.trend * 6),
                    round((state.air or 0) * 5),
                    action,
                    wait,
                )
                if key not in nxt or cost < nxt[key][0]:
                    nxt[key] = (cost, state, action, wait, path + (action,))
        beam = sorted(nxt.values(), key=lambda x: x[0])[:16]

    def terminal(node):
        return (
            node[0]
            + 2 * (node[1].probe - baseline[-1].probe) ** 2
            + max(0.0, baseline[-1].probe - node[1].probe)
            * max(0.0, values[-1])
            * 0.2
            * (m.kw or 1.0)
        )

    ranked = sorted(beam, key=terminal)
    path = ranked[0][4]
    states, u, cost = simulate(m, initial, slots, path)

    # Compare discretionary changes against returning to normal as soon as
    # allowed. Keep the unmodified baseline for reporting and billing estimates.
    fallback = path[:locked] + bases[locked:]
    reference, ref_u, ref_cost = (
        simulate(m, initial, slots, fallback)
        if fallback != bases
        else (baseline, base_u, base_cost)
    )

    def rejected(prediction, cents):
        worse = any(
            discomfort(a, p) > discomfort(b, p) + 0.01
            for a, b in zip(prediction, reference, strict=True)
        )
        cold_end = prediction[-1].probe < reference[-1].probe - 0.15 or (
            reference[-1].air is not None and prediction[-1].air < reference[-1].air - 0.1
        )
        return (cents - ref_cost) * (m.kw or 1) >= -0.02 or worse or cold_end

    if (
        locked < len(slots)
        and rejected(states, cost)
        and sum(discomfort(s, p) for s in states) + 0.05 >= sum(discomfort(s, p) for s in reference)
    ):
        path, states, u, cost = fallback, reference, ref_u, ref_cost
        # Search shorter price windows if a cheap but unrecovered finish
        # crowded out paths that pay back the heat before the horizon ends.
        if varying and m.kw and not any(x.guarded for x in slots):
            best = 0.0
            for candidate in recovery_paths(ranked, slots, bases, p, mode, locked):
                prediction, effort, cents = simulate(m, initial, slots, candidate)
                if rejected(prediction, cents):
                    continue
                # The mandatory portion costs the same for every alternative.
                tail = candidate[locked:]
                start = candidate[locked - 1] if locked else p.base
                moves = sum(abs(a - b) for a, b in zip((start,) + tail, tail))
                gain = strength * (ref_cost - cents) * m.kw - 0.055 * moves
                gain -= 0.014 * sum((a - b) ** 2 for a, b in zip(tail, bases[locked:], strict=True))
                if gain > best:
                    best = gain
                    path, states, u, cost = candidate, prediction, effort, cents
    target = path[0]
    reason = (
        "comfort limit"
        if discomfort(initial, p)
        else "power limit"
        if slots[0].guarded
        else "floor drying"
        if slots[0].drying
        else "external heat"
        if slots[0].external and target == p.base
        else "return heating"
        if slots[0].returning and target == bases[0]
        else "away"
        if mode == "away" or slots[0].away
        else "night"
        if slots[0].setback
        else "preheating"
        if target > p.base
        else "using stored heat"
        if target < p.base
        else "small price spread"
        if not varying
        else "maintaining"
    )
    s = initial
    coast = None
    for i, slot in enumerate(slots):
        if s.probe <= bases[i] or (
            p.air_low is not None and s.air is not None and s.air <= p.air_low
        ):
            coast = i * 15
            break
        s = m.advance(s, p.low, slot.outside, slot.sun)
    return Decision(target, reason, path, states, u, base_u, cost, base_cost, coast)


def recovery_paths(ranked, slots, bases, p, mode, locked):
    """Retry finalists, then a short reduction through a peak with optional preheat."""
    for node in ranked[1:]:
        yield node[4]
    if mode == "away" or any(b != p.base for b in bases):
        return
    prefix = ranked[0][4][:locked]
    slots, bases = slots[locked:], bases[locked:]
    n = len(slots)
    rates = [x.price for x in slots]
    average = sum(rates) / n
    minimum = p.minimum

    # Reserve at least an hour of normal operation after the reduction.
    # Check every legal start, then simulate the best windows at each length.
    def free(i, j):
        if prefix and prefix[-1] != p.base and 0 < i < minimum:
            return False
        return all(
            not (x.external or x.drying or x.returning or x.away or x.setback) for x in slots[i:j]
        )

    for length in sorted({minimum, max(minimum, 8), max(minimum, 16), max(minimum, 24)}):
        eligible = []
        for i in range(n - length - 3):
            j = i + length
            price = sum(rates[i:j]) / length
            if price <= average or not free(i, j):
                continue
            if price - min(rates[j : j + 24]) < p.spread * 0.2:
                continue
            eligible.append((price, i))
        if not eligible:
            continue
        peak, start = max(eligible)
        end = start + length
        for low in (x for x in p.targets(p.base) if x < p.base):
            path = bases[:start] + (low,) * length + bases[end:]
            yield prefix + path
            for duration in sorted({minimum, max(minimum, 8)}):
                possible = []
                for i in range(max(0, start - duration - 48), start - duration + 1):
                    j = i + duration
                    if 0 < start - j < minimum or not free(i, j):
                        continue
                    if p.no_late_boost and any(x.hour == 23 for x in slots[i:j]):
                        continue
                    price = sum(rates[i:j]) / duration
                    if peak - price >= p.spread:
                        possible.append((price, i))
                if possible:
                    _, i = min(possible)
                    for high in (x for x in p.targets(p.base) if x > p.base):
                        yield prefix + path[:i] + (high,) * duration + path[i + duration :]
