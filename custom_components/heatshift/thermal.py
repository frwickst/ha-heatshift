"""Local thermal identification. Time is UTC epoch seconds, temperatures are Celsius."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from statistics import mean

STEP = 900


@dataclass(frozen=True, slots=True)
class Sample:
    ts: int
    probe: float  # Feedback used by the physical thermostat
    target: float
    outside: float
    air: float | None = None  # Independent room sensor, if available
    demand: float | None = None  # Requested fraction, not measured energy
    watts: float | None = None
    price: float | None = None  # cents/kWh
    home: bool | None = None
    load: float | None = None  # whole-house watts
    sun: float = 0.0  # daylight proxy, UV index


def limit(x, lo, hi):
    return min(hi, max(lo, x))


def number(value, lo=-1e6, hi=1e6):
    try:
        n = float(value)
        return n if isfinite(n) and lo <= n <= hi else None
    except (ValueError, TypeError):
        return None


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def regression(rows, bounds):
    """Bounded ridge regression by coordinate descent. Non-negative heat transfer."""
    if not rows:
        raise ValueError("No observations")
    y = [r[1] for r in rows]
    columns = list(zip(*(r[0] for r in rows), strict=True))
    beta = [0.0] * len(bounds)
    residual = list(y)
    denom = [dot(x, x) + penalty for x, (_, _, penalty) in zip(columns, bounds, strict=True)]
    for _ in range(45):
        change = 0.0
        for j, (x, (lo, hi, penalty)) in enumerate(zip(columns, bounds, strict=True)):
            delta = (
                limit(beta[j] + (dot(x, residual) - penalty * beta[j]) / denom[j], lo, hi) - beta[j]
            )
            if abs(delta) > 1e-8:
                beta[j] += delta
                change = max(change, abs(delta))
                residual = [r - delta * v for r, v in zip(residual, x, strict=True)]
        if change < 0.00001:
            break
    return tuple(beta)


@dataclass(frozen=True, slots=True)
class State:
    probe: float
    air: float | None
    trend: float = 0.0
    air_trend: float = 0.0


def initial(p, prev=None):
    if prev is None or p.ts - prev.ts != STEP:
        return State(p.probe, p.air)
    return State(
        p.probe,
        p.air,
        limit(p.probe - prev.probe, -1, 1),
        limit(p.air - prev.air, -0.6, 0.6) if p.air is not None and prev.air is not None else 0.0,
    )


def thermal_features(s, target, outside):
    gap = target - s.probe
    return (
        1.0,
        max(0.0, gap),
        min(0.0, gap),
        s.trend,
        (outside - s.probe + 22) / 10,
        (s.air - s.probe + 3) if s.air is not None else 0.0,
    )


def room_features(s, outside, sun):
    return (1.0, s.probe - s.air - 3, (outside - s.air + 20) / 10, s.air_trend, sun)


def duty_features(s, target):
    gap = target - s.probe
    return (1.0, max(0.0, gap), min(0.0, gap), s.trend)


@dataclass(frozen=True)
class Model:
    probe: tuple
    room: tuple | None
    duty: tuple | None
    source: str
    count: int
    scale: float = 1.0
    kw: float = 0.0

    def advance(self, s, target, outside, sun=0.0):
        change = limit(dot(self.probe, thermal_features(s, target, outside)), -1.0, 1.0)
        air_change = 0.0
        air = None
        if self.room and s.air is not None:
            air_change = limit(dot(self.room, room_features(s, outside, sun)), -0.6, 0.6)
            air = s.air + air_change
        return State(s.probe + change, air, change, air_change)

    def effort(self, s, target, outside=None):
        if self.duty:
            features = duty_features(s, target)
            if len(self.duty) == 5:
                features += (heat_loss(s, outside),)
            return limit(self.scale * dot(self.duty, features), 0.0, 1.0)
        return limit(0.2 + 0.3 * (target - s.probe), 0.0, 1.0)


def examples(samples):
    for a, b, c in zip(samples, samples[1:], samples[2:]):
        if b.ts - a.ts != STEP or c.ts - b.ts != STEP:
            continue
        if abs(c.probe - b.probe) > 1.5 or abs(b.probe - a.probe) > 1.5:
            continue
        yield initial(b, a), b, c


def heat_loss(state, outside):
    return limit((state.probe - outside - 22) / 10, -2, 3) if outside is not None else 0.0


def fit_duty(rows):
    """Only add a weather coefficient if it improves held-out duty estimates."""
    limits = [(0, 1, 1), (0, 1, 2), (0, 1, 2), (-0.5, 0, 2)]

    def train(sample, weather):
        if weather:
            return regression(sample, limits + [(0, 0.25, 4)])
        return regression([(x[:4], y) for x, y in sample], limits)

    if len(rows) >= 192:
        split = 3 * len(rows) // 4

        def error(weather):
            coeff = train(rows[:split], weather)
            return mean(abs(limit(dot(coeff, x[: len(coeff)]), 0, 1) - y) for x, y in rows[split:])

        if error(True) < error(False) * 0.97:
            return train(rows, True)
    return train(rows, False)


def fit(samples, rated_w=0):
    probe, room, measured, requested = [], [], [], []
    for s, b, c in examples(samples):
        probe.append((thermal_features(s, b.target, b.outside), c.probe - b.probe))
        if b.air is not None and c.air is not None and abs(c.air - b.air) < 1.0:
            room.append((room_features(s, b.outside, b.sun), c.air - b.air))
        if b.watts is not None and rated_w > 0:
            measured.append(
                (
                    duty_features(s, b.target) + (heat_loss(s, b.outside),),
                    limit(b.watts / rated_w, 0, 1),
                )
            )
        if b.demand is not None:
            requested.append((duty_features(s, b.target) + (heat_loss(s, b.outside),), b.demand))
    if len(probe) < 96:
        return None
    p = regression(
        probe,
        [(-0.3, 0.3, 2), (0, 0.55, 4), (0, 0.45, 4), (0, 0.75, 1), (0, 0.15, 10), (0, 0.12, 4)],
    )
    r = (
        regression(room, [(-0.2, 0.2, 2), (0, 0.12, 5), (0, 0.15, 10), (0, 0.6, 1), (0, 0.05, 12)])
        if len(room) >= 96
        else None
    )
    d = None
    source = "proxy"
    for rows, label in ((measured, "meter"), (requested, "demand")):
        if len(rows) >= 96 and max(x[1] for x in rows) - min(x[1] for x in rows) > 0.03:
            d = fit_duty(rows)
            source = label
            break
    return Model(p, r, d, source, len(probe))


@dataclass(frozen=True)
class Validation:
    count: int = 0
    mae: float | None = None
    persistence: float | None = None
    air_mae: float | None = None
    air_persistence: float | None = None
    air_count: int = 0
    excited: bool = False

    @property
    def ready(self):
        return (
            self.excited
            and self.count >= 48
            and self.mae is not None
            and self.mae <= 0.6
            and self.mae < self.persistence
        )

    @property
    def room_ready(self):
        return (
            self.air_count >= 48
            and self.air_mae is not None
            and self.air_mae <= 0.6
            and self.air_mae <= self.air_persistence + 0.05
        )


def validate(samples, rated_w=0, horizon=8):
    """Chronologically held-out response conditional on recorded target path.
    Outdoor temperature persists from origin. Never use future measured duty.
    """
    split = int(0.75 * len(samples))
    train = samples[:split]
    model = fit(train, rated_w)
    if not model:
        return Validation()
    errors, flat, air, air_flat = [], [], [], []
    for i in range(split, len(samples) - horizon):
        b = samples[i]
        end = samples[i + horizon]
        if end.ts - b.ts != STEP * horizon:
            continue
        state = initial(b, samples[i - 1])
        for p in samples[i : i + horizon]:
            state = model.advance(state, p.target, b.outside, b.sun)
        errors.append(abs(state.probe - end.probe))
        flat.append(abs(b.probe - end.probe))
        if state.air is not None and end.air is not None:
            air.append(abs(state.air - end.air))
            air_flat.append(abs(b.air - end.air))

    def avg(a):
        return round(mean(a), 4) if a else None

    changes = sum(
        abs(a.target - b.target) >= 0.45 for a, b in zip(train, train[1:]) if b.ts - a.ts == STEP
    )
    return Validation(
        len(errors),
        avg(errors),
        avg(flat),
        avg(air),
        avg(air_flat),
        len(air),
        changes >= 4 and model.probe[1] > 0.01 and model.probe[2] > 0.01,
    )


def quarters(points):
    """UTC quarter samples. Input points are observations at the start of five-minute slots."""
    by_ts = {p.ts: p for p in points}
    out = []
    for ts, p in sorted(by_ts.items()):
        if ts % STEP:
            continue
        group = [by_ts.get(ts + i) for i in (0, 300, 600)]
        if None in group or len({v.target for v in group}) != 1:
            continue

        def avg(key):
            vals = [getattr(v, key) for v in group]
            return mean(vals) if None not in vals else None

        out.append(
            Sample(
                ts,
                p.probe,
                p.target,
                p.outside,
                p.air,
                avg("demand"),
                avg("watts"),
                p.price,
                p.home,
                p.load,
                p.sun,
            )
        )
    return out
