"""Read-only identification and evaluation. No access to climate services."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from statistics import mean

from .external import ACTIVE
from .thermal import STEP, dot, fit, initial, limit, regression


def split_day(now, tz, days=1):
    today = datetime.fromtimestamp(now, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((today - timedelta(days=days)).timestamp()), int(today.timestamp())


def temperature_check(rows, cut, end):
    """Two hours conditional on actual target path, outdoor held at origin."""
    m = fit([p for p in rows if p.ts < cut])
    scores = defaultdict(list)
    if m:
        for i in range(1, len(rows) - 8):
            b, e = rows[i], rows[i + 8]
            if (
                b.ts < cut
                or e.ts >= end
                or e.ts - b.ts != 8 * STEP
                or b.ts - rows[i - 1].ts != STEP
            ):
                continue
            path = rows[i : i + 8]
            s = initial(b, rows[i - 1])
            for p in path:
                s = m.advance(s, p.target, b.outside, b.sun)
            tag = (
                "changed"
                if any(abs(p.target - rows[i - 1].target) >= 0.05 for p in path)
                else "steady"
            )
            scores[tag].append((abs(s.probe - e.probe), abs(e.probe - b.probe)))
    return {
        k: dict(n=len(v), mae=mean(x for x, y in v), flat=mean(y for x, y in v))
        for k, v in scores.items()
    }


def features(s, target, outside, prev, age, source):
    gap = target - s.probe
    return (
        1.0,
        max(0, gap),
        min(0, gap),
        s.trend,
        (s.probe - outside - 22) / 10,
        s.probe - s.air - 3 if s.air is not None else 0.0,
        prev,
        min(age / 8, 1),
        float(source == "Heating"),
        float(source == "Residual heat"),
    )


@dataclass(frozen=True)
class Calibration:
    duty: tuple
    warmth: dict
    errors: dict
    valid: bool

    def predict(self, s, target, x, prev, age, source):
        return limit(dot(self.duty, features(s, target, x.outside, prev, age, source)), 0.0, 1.0)

    def advance(self, model, s, target, x, source):
        nxt = model.advance(s, target, x.outside, x.sun)
        rise = self.warmth.get(source, 0.0)
        return replace(nxt, probe=nxt.probe + rise, trend=nxt.trend + rise)


def learn(points, ledger, raw, warm, cut, end, base, external=False):
    """Train only on earlier dates. Evaluate complete quarters on the held-out date."""
    lookup = {p.ts: p for p in points}
    records = []
    age = 0
    last = None
    for t, b in sorted(lookup.items()):
        if t % STEP or t >= end:
            continue
        parts = [ledger.get(t + i) for i in range(-STEP, STEP, 300)]
        if not all(parts) or t - STEP not in lookup or t + STEP not in lookup:
            continue
        targets = {p.get("acknowledged") for p in parts[3:]}
        if None in targets or len(targets) != 1:
            continue
        target = targets.pop()
        age = age + 1 if last == (t - STEP, target) else 0
        last = (t, target)
        if external and raw.get(t, -1) < 0:
            continue
        source = "Heating" if raw.get(t) == ACTIVE else "Residual heat" if t in warm else "Inactive"
        prev = sum(p["seconds"] for p in parts[:3]) / STEP
        duty = sum(p["seconds"] for p in parts[3:]) / STEP
        kw = mean(p["watts"] for p in parts[3:]) / 1000
        s = initial(b, lookup[t - STEP])
        records.append(
            (
                t,
                features(s, target, b.outside, prev, age, source),
                duty,
                kw,
                b,
                source,
                target,
                lookup[t + STEP].probe - b.probe,
            )
        )
    train = [r for r in records if r[0] + STEP < cut]
    hold = [r for r in records if r[0] >= cut]
    stats = dict(start=cut, end=end, training=len(train), checks=len(hold), valid=False)
    if len(train) < 96 or not hold:
        return None, stats
    coeff = regression(
        [(r[1], r[2]) for r in train],
        [
            (0, 1, 0.1),
            (0, 1, 0.5),
            (0, 1, 0.5),
            (-1, 1, 1),
            (0, 0.8, 1),
            (-0.5, 0.5, 1),
            (-1, 1, 1),
            (-0.5, 0.5, 2),
            (-0.8, 0, 2),
            (-0.8, 0, 2),
        ],
    )

    # Estimate excess probe rise relative to matched normal target gaps.
    def bucket(r):
        return (round((r[6] - r[4].probe) * 2), int(r[4].outside // 5))

    normal = defaultdict(list)
    for r in train:
        if r[5] == "Inactive":
            normal[bucket(r)].append(r[7])
    warmth = {}
    for source in ("Heating", "Residual heat"):
        residual = [
            r[7] - mean(normal[bucket(r)])
            for r in train
            if r[5] == source and len(normal[bucket(r)]) >= 4
        ]
        if len(residual) >= 8:
            warmth[source] = limit(mean(residual), 0, 0.4)
    baseline = mean(r[2] for r in train)
    errors = defaultdict(list)
    for t, x, duty, kw, b, source, target, _ in hold:
        err = (limit(dot(coeff, x), 0, 1) - duty) * kw / 4
        ref = (baseline - duty) * kw / 4
        errors["all"].append((err, ref, b.price))
        errors[(target, int(b.outside // 5) * 5, source)].append((err, ref, b.price))

    def score(v):
        return dict(
            n=len(v),
            mae=mean(abs(a) for a, _, _ in v),
            reference=mean(abs(b) for _, b, _ in v),
            bias=sum(a for a, _, _ in v),
            cost_bias=sum(a * p / 100 for a, _, p in v)
            if all(p is not None for _, _, p in v)
            else None,
        )

    stats.update(score(errors.pop("all")))
    stats.update(
        warmth=warmth,
        groups=[
            dict(target=k[0], outside=k[1], source=k[2], **score(v)) for k, v in errors.items()
        ],
    )
    stats["valid"] = len(hold) >= (end - cut) // STEP * 0.8 and stats["mae"] < stats["reference"]
    bounds = {k: score(v)["mae"] for k, v in errors.items() if len(v) >= 8 and k[0] == base}
    return Calibration(coeff, warmth, bounds, stats["valid"]), stats


def evaluate(db, rows, training, now, tz, source, base):
    from .thermal import quarters

    cut, end = split_day(now, tz)
    ledger = db.relay_ledger(now - 14 * 86400, now)
    model, stats = learn(
        rows, ledger, source.raw.copy(), source.warm.copy(), cut, end, base, bool(source.entity)
    )
    stats["temperature"] = temperature_check(quarters(training), cut, end)
    return model, stats
