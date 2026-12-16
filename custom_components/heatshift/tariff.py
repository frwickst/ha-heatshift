"""Economic dispatch of a thermostatic heat store. No actuator calls."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from statistics import StatisticsError, fmean, linear_regression

from .planner import Decision, base_for, simulate
from .savings import readiness, room
from .thermal import STEP, limit


@dataclass(frozen=True)
class Response:
    """Nominal duty, change in duty per degree, degrees per energized quarter."""

    duty: float
    slope: float
    gain: float
    loss: float = 0.035


def identify_response(rows, kw, scale, meter):
    """Fit on past complete hours only. Carry physical power units into duty."""
    if not kw:
        return None
    samples = {x.ts: x for x in rows}
    pairs = []
    for t, x in samples.items():
        end = samples.get(t + 3600)
        if not end:
            continue
        duty = []
        for j in range(0, 3600, 300):
            a = samples.get(t + j)
            if a is None:
                break
            v = a.watts if meter else a.demand
            if v is None:
                break
            duty.append(limit(v / (1000 * kw) if meter else v * scale, 0, 1))
        if len(duty) == 12:
            pairs.append((fmean(duty), end.probe - x.probe, x.target - x.probe))
    if len(pairs) < 96:
        return None
    u, delta, gap = zip(*pairs, strict=True)
    try:
        gain = linear_regression(u, delta).slope
        slope = linear_regression(gap, u).slope
    except StatisticsError:
        return None
    if min(gain, slope) <= 0 or not 0.01 < fmean(u) < 0.99:
        return None
    return Response(fmean(u), limit(slope, 0.1, 0.6), limit(gain, 0.4, 3) / 4)


def opportunity(prices, r):
    """Marginal avoided price of a kWh stored now in a linear thermostat."""
    decay = 1 - r.gain * (r.slope + r.loss)
    value = max(0.0, fmean(prices)) * r.slope / (r.slope + r.loss)
    out = []
    for price in reversed(prices):
        out.append(value)
        value = r.gain * r.slope * price + decay * value
    return out[::-1]


N = 50


@lru_cache(maxsize=32)
def transitions(r, actions, low, high):
    """Linear interpolation between neighboring states, with hard probe bounds."""
    table = []
    for k in range(N + 1):
        s = low + (high - low) * k / N
        opts = []
        for a in actions:
            duty = limit(r.duty + r.slope * (a - s), 0, 1)
            after = s + r.gain * (duty - r.duty - r.loss * s)
            if not low - 1e-8 <= after <= high + 1e-8:
                continue
            index = limit(N * (after - low) / (high - low), 0, N)
            j = min(N - 1, int(index))
            opts.append((a, duty, j, index - j))
        if not opts:
            raise ValueError("No compatible temperature transition")
        table.append(opts)
    return table


def action_set(p):
    a = round(int((p.low - p.base) / p.step - 1e-6) * p.step, 4)
    b = round(int((p.high - p.base) / p.step + 1e-6) * p.step, 4)
    return tuple(
        sorted(
            {round(x - p.base, 4) for x in p.targets(p.base)} | {a, b}, key=lambda x: (abs(x), x)
        )
    )


def solve(r, slots, p, lo=None, hi=None):
    """Bellman recursion over published quarters. Use each policy row with feedback.

    Costs are divided by a fixed kW/400, leaving cents/kWh times fraction
    energized. Clipping is explicit. No kWh or switching penalty.
    """
    low = p.low - p.base if lo is None else lo
    high = p.high - p.base if hi is None else hi
    if not low < 0 < high or not slots:
        raise ValueError("Expected a bounded temperature range and published slots")
    actions = action_set(p)
    normal = transitions(r, actions, low, high)
    restricted = transitions(r, tuple(a for a in actions if a <= 0), low, high)
    maintain = transitions(r, (0.0,), low, high) if any(x.drying for x in slots) else None
    # Repay any missing heat at a nonnegative reference price. No credit for surplus.
    settlement = max(0.0, fmean(x.price for x in slots))
    costs = [max(0.0, -low - (high - low) * k / N) * settlement / r.gain for k in range(N + 1)]
    policy = {}
    for x in reversed(slots):
        choices = (
            maintain
            if x.drying and not x.guarded
            else restricted
            if (p.no_late_boost and x.hour == 23 or x.external or x.guarded or x.away or x.setback)
            else normal
        )
        following = []
        offsets = []
        for options in choices:
            best = float("inf")
            for a, u, j, w in options:
                total = u * x.price + costs[j] + w * (costs[j + 1] - costs[j])
                if total < best:
                    best = total
                    optimal = a
            following.append(best)
            offsets.append(optimal)
        policy[x.ts] = (low, high, offsets)
        costs = following
    return policy


def choose(row, s, p, x):
    low, high, offsets = row
    # In-flight energy still reaches the sensor after changing the target.
    position = s.probe - p.base + 0.65 * s.trend
    k = round(limit((position - low) / (high - low), 0, 1) * N)
    target = p.base if x.drying and not x.guarded else p.base + offsets[k]
    air = s.probe if p.kind == "room" else s.air
    if s.probe <= p.low + 0.1:
        target = p.base
    if s.probe >= p.high - 0.1:
        target = min(target, p.base)
    if air is not None:
        lower = max(p.normal_min, p.air_low if p.air_low is not None else p.normal_min)
        upper = min(p.boost_max, p.air_high if p.air_high is not None else p.boost_max)
        trend = s.trend if p.kind == "room" else s.air_trend
        if air + min(0.0, trend * 2) < lower + 0.2:
            target = p.base + max(action_set(p))
        if air >= upper - 0.2:
            target = p.base + min(action_set(p))
    if x.guarded or (p.no_late_boost and x.hour == 23) or x.away or x.setback:
        target = min(target, p.base)
    return round(target, 3)


def published(quotes, start, tz):
    """Use tomorrow only once its entire local day arrived, including DST days."""
    today = datetime.fromtimestamp(start, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    midnight = int((today + timedelta(days=1)).timestamp())
    end = int((today + timedelta(days=2)).timestamp())
    if not all(quotes.get(t) is not None for t in range(midnight, end, STEP)):
        end = midnight
    return {t: v for t, v in quotes.items() if int(today.timestamp()) <= t < end and v is not None}


def check(p, model, obs):
    if p.kind not in ("floor", "room"):
        return "tariff needs resistive heating"
    issue = readiness(p, model, obs)
    if issue:
        return issue.replace("savings", "tariff")
    if not p.deep_min <= room(obs, p) <= p.boost_max:
        return "check room sensor and limits"
    return ""


def preview(model, initial, slots, p, response):
    """Project the entire supplied horizon with the common predictor."""
    policy = solve(response, slots, p)
    usual = [base_for(p, x, "tariff") for x in slots]
    path = []
    state = initial
    for x, base in zip(slots, usual, strict=True):
        target = choose(policy[x.ts], state, p, x)
        if x.away or x.setback:
            target = min(base, target)
        path.append(target)
        state = model.advance(state, target, x.outside, x.sun)
    states, effort, cost = simulate(model, initial, slots, path)
    _, baseline, base_cost = simulate(model, initial, slots, usual)
    return Decision(
        path[0], "tariff preview", tuple(path), states, effort, baseline, cost, base_cost, None
    )
