"""Identify passive cooling in complete, contiguous zero-request episodes."""

from dataclasses import dataclass
from math import ceil
from statistics import mean, median

from .thermal import State, dot, initial, limit, quarters, regression, room_features
from .thermal import fit as thermal_fit


def features(s, outside, prior):
    # A previous request can keep warming a probe after the relay opens.
    return (
        1.0,
        (outside - s.probe + 22) / 10,
        s.trend,
        prior,
        (s.air - s.probe + 3) if s.air is not None else 0.0,
    )


def quantile(values, fraction=0.9):
    return sorted(values)[ceil(len(values) * fraction) - 1]


@dataclass(frozen=True)
class Cooling:
    runs: int = 0
    coeff: tuple = ()
    samples: tuple = ()
    errors: tuple = ()
    margins: tuple = ()
    lag: int = 1
    bounds: tuple = ()
    restarts: int = 0

    @property
    def horizon(self):
        return len(self.margins)

    def advance(self, m, s, slot, prior):
        delta = limit(dot(self.coeff, features(s, slot.outside, prior)), -1.0, 0.35)
        air = None
        change = 0.0
        if m.room and s.air is not None:
            change = limit(dot(m.room, room_features(s, slot.outside, slot.sun)), -0.6, 0.6)
            air = s.air + change
        return State(s.probe + delta, air, delta, change)

    def supported(self, s, slot):
        if not self.horizon:
            return False
        lo, hi, cold, warm = self.bounds
        return lo - 0.5 <= s.probe <= hi + 0.5 and cold - 2 <= slot.outside <= warm + 2


def duty(row, rated):
    if row.demand is not None:
        return row.demand
    if row.watts is not None and rated > 0:
        return limit(row.watts / rated, 0, 1)
    return None


def prior_duty(rows, ts, rated):
    samples = [duty(x, rated) for x in rows if ts - 900 <= x.ts < ts]
    if len(samples) != 3 or None in samples:
        return None
    return mean(samples)


def episodes(rows, rated):
    """Use one independent start per run. Never bridge unavailable samples."""
    index = {x.ts: x for x in rows}

    def zero(x):
        return x is not None and duty(x, rated) == 0 and (x.watts is None or x.watts <= 2)

    for x in rows:
        t = x.ts
        if not zero(x) or t - 900 not in index or t - 300 not in index:
            continue
        if (duty(index[t - 300], rated) or 0) <= 0:
            continue
        history = [duty(index[t - j], rated) for j in (900, 600, 300) if t - j in index]
        if len(history) != 3 or None in history:
            continue
        sequence = []
        while (
            len(sequence) < 8
            and all(zero(index.get(t + j)) for j in (0, 300, 600))
            and t + 900 in index
        ):
            a, b = index[t], index[t + 900]
            if abs(a.probe - b.probe) > 1 or (a.air is None) != (b.air is None):
                break
            sequence.append(
                (initial(a, index[t - 900]), a, b, mean(history) if not sequence else 0.0)
            )
            t += 900
        if sequence:
            yield sequence


def learn_cooling(rows, m, rated=0):
    runs = list(episodes(rows, rated))
    empty = Cooling(len(runs))
    if not m or len(runs) < 12:
        return empty
    split = int(len(runs) * 0.65)
    train, validation = runs[:split], runs[split:]

    def fit(groups):
        return regression(
            [
                (features(s, a.outside, u), b.probe - a.probe)
                for group in groups
                for s, a, b, u in group
            ],
            [(-0.6, 0.05, 0.1), (0, 0.3, 1), (0, 0.8, 1), (0, 1, 0.1), (0, 0.15, 1)],
        )

    if sum(map(len, train)) < 20:
        return empty
    early = thermal_fit(quarters([x for x in rows if x.ts < validation[0][0][1].ts]), rated)
    if not early or (m.room and not early.room):
        return empty
    model = Cooling(coeff=fit(train))
    results = [[] for _ in range(8)]
    for group in validation:
        state = group[0][0]
        for j, (_, a, b, u) in enumerate(group):
            state = model.advance(early, state, a, u)
            error = abs(state.probe - b.probe)
            if state.air is not None:
                error = max(error, abs(state.air - b.air))
            results[j].append(error)
    samples = []
    errors = []
    margins = []
    for group in results:
        if len(group) < 4 or mean(group) > 0.35 or quantile(group) > 0.55:
            break
        samples.append(len(group))
        errors.append(round(mean(group), 3))
        margins.append(max(0.15, round(quantile(group) + 0.05, 3), margins[-1] if margins else 0))
    # Learn the delay to the first detectable rise following renewed demand.
    by_ts = {x.ts: x for x in rows}
    lags = []
    for end in rows:
        # A restart need not land exactly on a quarter-hour boundary.
        if (duty(end, rated) or 0) <= 0 or not all(
            (point := by_ts.get(end.ts - offset)) and duty(point, rated) == 0
            for offset in (300, 600, 900)
        ):
            continue
        for minutes in range(5, 65, 5):
            item = by_ts.get(end.ts + minutes * 60)
            if not item or (duty(item, rated) or 0) <= 0:
                break
            # Include sustained requests still waiting for a rise after an hour.
            if item.probe >= end.probe + 0.09 or minutes == 60:
                lags.append(minutes)
                break
    lag = ceil(median(lags) / 15) if len(lags) >= 5 else 2
    probes = [a.probe for group in runs for _, a, _, _ in group]
    outdoors = [a.outside for group in runs for _, a, _, _ in group]
    return Cooling(
        len(runs),
        fit(runs),
        tuple(samples),
        tuple(errors),
        tuple(margins),
        lag,
        (min(probes), max(probes), min(outdoors), max(outdoors)),
        len(lags),
    )
