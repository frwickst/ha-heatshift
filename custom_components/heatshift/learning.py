"""Measure learning coverage and plan bounded, explicitly requested setpoint tests."""

from bisect import bisect_left
from dataclasses import replace
from statistics import mean

from . import relay
from .thermal import STEP, examples, fit, quarters, validate

FIT = 96
CHECKS = 48
HORIZON = 8
RETRY = 3600


def coverage(rows, now, air):
    """Estimate the first viable split assuming uninterrupted future observations."""
    data = quarters(rows)
    n = len(data)
    valid = [b.ts for _, b, _ in examples(data)]
    completed = set(valid)
    changes = [
        b.ts
        for a, b in zip(data, data[1:])
        if b.ts - a.ts == STEP and abs(a.target - b.target) >= 0.45
    ]
    windows = [
        i
        for i in range(n - HORIZON)
        if data[i + HORIZON].ts - data[i].ts == HORIZON * STEP
        and (not air or (data[i].air is not None and data[i + HORIZON].air is not None))
    ]
    from_split = len(windows) - bisect_left(windows, n * 3 // 4)
    # No future sample is used in the model. Only count potential contiguous windows.
    next_at = (now // STEP) * STEP
    if data and data[-1].ts == next_at:
        next_at += STEP
    by_ts = {p.ts for p in rows}
    if any(t not in by_ts for t in range(next_at, now + 1, 300)):
        next_at += STEP
    suffix = 0
    for p in reversed(data):
        if p.ts != next_at - (suffix + 1) * STEP or (air and p.air is None):
            break
        suffix += 1
    ends = [i for i in range(2, n) if data[i - 1].ts in completed]
    eta = None
    for more in range(226):
        split = (n + more) * 3 // 4
        available = len(windows) - bisect_left(windows, split)
        available += max(0, n + more - HORIZON - max(split, n - min(suffix, HORIZON)))
        training = bisect_left(ends, split) + max(0, split - max(n, n - suffix + 2))
        if training >= FIT and available >= CHECKS:
            eta = now if not more else next_at + more * STEP
            break
    return dict(
        observations=len(rows),
        quarters=n,
        examples=len(valid),
        windows=from_split,
        changes=len(changes),
        training_changes=sum(t < data[n * 3 // 4].ts for t in changes),
        earliest=eta,
    )


def train(db, rows, now, policy, allow_relay):
    """Check independent thermal evidence from recorded relay on/off cycles."""
    data = quarters(rows)
    model = fit(data, policy.rated_w)
    v = validate(data, policy.rated_w)
    evidence = {}
    if allow_relay and rows:
        ledger = db.relay_ledger(max(rows[0].ts, now - 14 * 86400), now)
        evidence = relay.response(ledger, rows, policy.low)
        # Natural cycling identifies heat transfer. Still require one real
        # setpoint excursion and return to establish thermostat responsiveness.
        if evidence.get("gain") and not v.excited and model:
            train_rows = data[: len(data) * 3 // 4]
            fit_model = fit(train_rows, policy.rated_w)
            changes = [
                b.target - a.target
                for a, b in zip(train_rows, train_rows[1:])
                if b.ts - a.ts == STEP
            ]
            if (
                fit_model
                and min(fit_model.probe[1:3]) > 0.01
                and any(x >= 0.45 for x in changes)
                and any(x <= -0.45 for x in changes)
            ):
                v = replace(v, excited=True)
    return model, v, evidence


def eligible(cfg, mode, policy):
    return bool(
        mode == "balanced"
        and cfg["kind"] == "floor"
        and cfg.get("air")
        and cfg["allow_control"]
        and not cfg.get("external_heat")
        and policy.step == 0.5
        and policy.air_low is not None
        and policy.air_high is not None
        and policy.minimum <= 4
        and policy.low <= policy.base - 0.5
        and policy.high >= policy.base + 0.5
    )


def conditions(obs, p, slots):
    if len(slots) < 8 or any(
        x.away or x.guarded or x.external or x.drying or x.setback for x in slots[:4]
    ):
        return False
    if obs.air is None or not p.air_low + 0.5 <= obs.air <= p.air_high - 0.5:
        return False
    return p.low + 0.25 <= obs.probe <= p.high - 0.25


def trial(session, progress, obs, p, slots, now):
    """Offer at most two one-hour tests, with at least six hours between starts."""
    if now % STEP or session["attempts"] >= 2 or progress["changes"] >= 4:
        return None
    if now - session["started"] < 3600 or now - session.get("last", 0) < 21600:
        return None
    if progress["quarters"] < 4 or not conditions(obs, p, slots):
        return None
    if any(not 6 <= x.hour < 22 for x in slots[:4]):
        return None
    rate = mean(x.price for x in slots[:4])
    usual = mean(x.price for x in slots[:96])
    up = rate <= usual if not session["attempts"] else not session["up"]
    if up and rate > usual or not up and rate < usual:
        return None
    if up and obs.air >= p.air_high - 1 or not up and obs.air <= p.air_low + 1:
        return None
    return p.base + (0.5 if up else -0.5)
