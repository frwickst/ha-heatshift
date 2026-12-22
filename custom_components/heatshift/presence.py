"""Household occupancy overrides, evaluated per local heating quarter."""

import math
from dataclasses import replace
from datetime import datetime

from .planner import base_for, discomfort, simulate
from .planner import plan as optimize
from .thermal import STEP, number

DURATIONS = (0, 2, 4, 8, 24)
REDUCTIONS = tuple(n / 2 for n in range(21))
MODE_DEFAULTS = dict(
    home_hours=0,
    home_night=True,
    away_hours=0,
    away_drop=None,
    vacation_drop=None,
    lead=2,
    smart=False,
)


def validate_modes(values):
    """Only defaults for future activations. None preserves the individual room setting."""
    if set(values) != set(MODE_DEFAULTS):
        raise ValueError("Check all household mode settings.")
    for key in ("home_hours", "away_hours"):
        if type(values[key]) is not int or values[key] not in DURATIONS:
            raise ValueError("Choose a valid duration.")
    for key in ("away_drop", "vacation_drop"):
        v = values[key]
        if v is not None and (type(v) not in (int, float) or v not in REDUCTIONS):
            raise ValueError("Choose a reduction from 0 to 10°C in half-degree steps.")
    if type(values["home_night"]) is not bool:
        raise ValueError("Choose whether to use the night schedule.")
    validate_return(values["lead"], values["smart"])


def validate_return(lead, smart):
    if type(lead) is not int or not 0 <= lead <= 24:
        raise ValueError("Choose a return lead time from 0 to 24 hours.")
    if type(smart) is not bool or smart and not lead:
        raise ValueError("Smart return needs at least one hour.")


def automatic(follow=False, delay=30):
    return dict(mode="auto", follow=follow, delay=delay, start=None, end=None, lead=0)


def current(plan, now):
    """Expiration does not depend on Home Assistant being online at the return time."""
    return (
        automatic(plan["follow"], plan.get("delay", 30))
        if plan["end"] and now >= plan["end"]
        else plan
    )


def local_stamp(value, tz):
    try:
        local = datetime.strptime(value, "%Y-%m-%dT%H:%M")
        stamp = int(local.replace(tzinfo=tz).timestamp())
    except (TypeError, ValueError, OSError, OverflowError) as exc:
        raise ValueError("Choose a date and time.") from exc
    if local.minute % 15:
        raise ValueError("Use 00, 15, 30 or 45 minutes past the hour.")
    if local != datetime.fromtimestamp(stamp, tz).replace(tzinfo=None):
        raise ValueError("That time is skipped when clocks change. Choose another time.")
    if stamp != local.replace(tzinfo=tz, fold=1).timestamp():
        raise ValueError("That time occurs twice when clocks change. Choose another time.")
    return stamp


def configure(request, now, tz, defaults=None):
    defaults = MODE_DEFAULTS if defaults is None else defaults
    mode = request.get("mode")
    follow = request.get("follow")
    if mode not in ("auto", "home", "away", "vacation") or type(follow) is not bool:
        raise ValueError("Choose a household mode and presence setting.")
    delay = request.get("delay", 30)
    if type(delay) is not int or delay not in (0, 15, 30, 60, 120):
        raise ValueError("Choose a valid absence delay.")
    plan = automatic(follow, delay)
    plan["mode"] = mode
    # Freeze options with the explicit action. Editing a preset never edits a live trip.
    if mode == "home":
        plan["home_night"] = defaults["home_night"]
    if mode in ("away", "vacation"):
        plan["reduction"] = defaults[mode + "_drop"]
    if mode in ("home", "away"):
        hours = request.get("hours", defaults[mode + "_hours"])
        if type(hours) is not int or hours not in DURATIONS:
            raise ValueError("Choose a valid duration.")
        if hours:
            plan["end"] = (now // STEP + 1) * STEP + hours * 3600
    if mode == "vacation":
        start = (
            local_stamp(request.get("start"), tz) if request.get("start") else now // STEP * STEP
        )
        end = local_stamp(request.get("end"), tz)
        lead = request.get("lead", defaults["lead"])
        smart = request.get("smart", defaults["smart"])
        validate_return(lead, smart)
        if end - lead * 3600 <= max(start, now):
            raise ValueError("Allow time for the absence before return heating starts.")
        plan.update(start=start, end=end, lead=lead, smart=smart)
    return plan


def household(hass, plan, now):
    """Snapshot HA state on the event loop before a planner or preview runs."""
    plan = current(plan, now)
    state = hass.states.get("zone.home")
    count = number(state.state, 0, 1000) if state and not state.attributes.get("restored") else None
    away_at = None
    if count == 0 and plan["follow"] and plan.get("delay"):
        # last_changed survives identical state updates. Round up to a control
        # boundary so a just-departed household never gets an early setback.
        away_at = math.ceil((state.last_changed.timestamp() + plan["delay"] * 60) / STEP) * STEP
    return dict(plan=plan, occupied=None if count is None else count > 0, away_at=away_at)


def phase(plan, ts):
    if plan["end"] and ts >= plan["end"]:
        return "auto"
    if plan["mode"] == "vacation":
        if ts < plan["start"]:
            return "auto"
        if ts >= plan["end"] - plan["lead"] * 3600:
            return "return"
    return plan["mode"]


def apply(slots, context, zone_source=False):
    if not context:
        return slots
    plan = context["plan"]
    result = []
    for slot in slots:
        mode = phase(plan, slot.ts)
        if mode == "auto":
            away = slot.away
            if plan["follow"] and not zone_source:
                away = context["occupied"] is False and slot.ts >= (context.get("away_at") or 0)
            # A scheduled return is stronger evidence than projecting today's
            # empty house beyond the trip. Re-read presence once the trip ends.
            if plan["mode"] == "vacation" and slot.ts >= plan["end"]:
                away = False
        else:
            away = mode in ("away", "vacation")
        # A smart return may convert part of the window back to Vacation.
        # Keep its reduction on those slots, applied only while actually away.
        reduction = plan.get("reduction") if mode in ("away", "vacation", "return") else None
        night = mode != "home" or plan.get("home_night", True)
        result.append(
            replace(slot, away=away, away_drop=reduction, setback=slot.setback if night else 0)
        )
    return result


def return_plan(m, state, slots, p, profile, previous, hold, context, resumed=None):
    """Price a later return against using the whole window, on the same horizon.

    Run the full controller at most twice. Screen possible delays by replaying
    the first plan, then check the winner again after actual optimization.
    """

    def solve(series):
        return optimize(m, state, series, p, profile, previous, hold)

    trip = context and context["plan"]
    if not trip or not trip.get("smart") or trip["mode"] != "vacation" or profile == "away":
        return slots, solve(slots), None

    end = trip["end"]
    start = end - 3600 * trip["lead"]
    first = max(0, (start - slots[0].ts) // STEP)
    stop = (end - slots[0].ts) // STEP
    if first >= len(slots) or stop <= 0:
        return slots, solve(slots), None
    start = max(start, slots[0].ts)
    full = [replace(s, returning=True) if start <= s.ts < end else s for s in slots]
    reference = solve(full)
    if stop > len(slots):
        return full, reference, dict(start=start, end=end, method="waiting")

    def result(series, decision, at, method):
        s = decision.states[stop - 1]
        return (
            series,
            decision,
            dict(
                start=at,
                end=end,
                method=method,
                probe=round(s.probe, 1),
                air=round(s.air, 1) if s.air is not None else None,
            ),
        )

    if resumed and resumed.get("trip") == trip and resumed["at"] <= slots[0].ts:
        return result(full, reference, resumed["at"], "started")
    if not m.kw or not m.duty:
        return result(full, reference, start, "fixed")

    def acceptable(states):
        # Never trade a worse limit breach or colder finish for apparent savings.
        if states[stop - 1].probe < base_for(p, full[stop - 1], profile) - 0.15:
            return False
        for i in (stop - 1, -1):
            a, b = states[i], reference.states[i]
            if a.probe < b.probe - 0.15 or (b.air is not None and a.air < b.air - 0.1):
                return False
        for i, (a, b) in enumerate(zip(states, reference.states, strict=True)):
            if discomfort(a, p) > discomfort(b, p) + 1e-6:
                return False
            if reference.floors:
                air = a.air if p.kind == "floor" else a.probe
                if not reference.floors[i] <= air <= reference.ceilings[i]:
                    return False
        return True

    # Leave a full minimum run before arrival. Do not shift drying or power holds.
    # Charge for extra catch-up after the horizon at the final or mean
    # tariff, whichever is higher. Never credit surplus heat.
    last = slots[-1]
    rate = max(0, last.price, sum(x.price for x in slots) / len(slots))

    def tail(s):
        energy = 0.0
        for _ in range(16):
            energy += m.effort(s, p.base, last.outside) / 4
            s = m.advance(s, p.base, last.outside, last.sun)
        return energy

    after = tail(reference.states[-1])

    def adjusted(states, cost):
        return cost + max(0, tail(states[-1]) - after) * rate

    best = reference.cost
    chosen = None
    path = list(reference.path)
    for i in range(first, stop - p.minimum):
        x = full[i]
        if x.drying or x.external or x.guarded or i < hold:
            break
        path[i] = base_for(p, replace(x, away=True), profile)
        states, _, cost = simulate(m, state, full, path)
        cost = adjusted(states, cost)
        if cost < best and acceptable(states):
            best, chosen = cost, i + 1
    if chosen is not None:
        candidate = [
            replace(s, away=True, returning=False) if first <= i < chosen else s
            for i, s in enumerate(full)
        ]
        decision = solve(candidate)
        if (
            adjusted(decision.states, decision.cost) < reference.cost
            and decision.cost * m.kw / 100 + decision.recovery
            < reference.cost * m.kw / 100 + reference.recovery
            and acceptable(decision.states)
        ):
            return result(candidate, decision, slots[chosen].ts, "smart")
    return result(full, reference, start, "full")
