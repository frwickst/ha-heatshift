"""Calendar-day estimates for acknowledged control, separate from the relay evidence test."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from math import fsum, isfinite

from .comparison import controlled, priced_blocks, recorded
from .thermal import STEP, Model, State


def midnight(day, tz):
    return int(datetime.combine(day, time(), tz).timestamp())


def dates(now, tz, days, until=None):
    """Page by local dates, never by fixed multiples of 24 hours."""
    today = datetime.fromtimestamp(now, tz).date()
    oldest = today - timedelta(days=399)
    last = date.fromisoformat(until) if until else today
    if not oldest <= last <= today:
        raise ValueError("Choose a day within the last 400 days.")
    first = max(oldest, last - timedelta(days=days - 1))
    result = []
    day = first
    while day <= last:
        start = midnight(day, tz)
        end = min(now // STEP * STEP, midnight(day + timedelta(days=1), tz))
        result.append((day.isoformat(), start, end))
        day += timedelta(days=1)
    return result


def amounts(minutes, expected, through, usual=None, plan=None, relay=None):
    return dict(
        minutes=minutes,
        expected=expected,
        rooms=int(minutes > 0),
        through=through,
        usual=usual,
        plan=plan,
        relay=relay,
        difference=usual - plan if minutes else None,
    )


def combine(items):
    items = list(items)
    covered = [item for item in items if item["minutes"]]

    def total(key):
        if not covered or any(item[key] is None for item in covered):
            return None
        return fsum(item[key] for item in covered)

    result = amounts(
        sum(x["minutes"] for x in covered),
        sum(x["expected"] for x in items),
        max((x["through"] for x in covered), default=None),
        total("usual"),
        total("plan"),
        total("relay"),
    )
    result["rooms"] = len(covered)
    return result


def completed(pairs, ledger, start, end):
    """Replay two matched policies. Never carry an advisory trajectory into a real run.

    The relay amount is an independent observation. Using it in the difference
    would credit demand-model error as a saving even on a flat schedule.
    """
    prior = None
    minutes = expected = 0
    usual = plan = relay = 0.0
    through = None
    for t, row in pairs:
        info = row.get("issued")
        if not info or not info.get("control") or t < start or t + STEP > end:
            continue
        expected = (end - start) // 60
        if (
            info.get("status") != "controlling"
            or info.get("phase") == "Coast"
            or not t <= info.get("at", 0) <= t + 25
            or not row.get("model", {}).get("kw")
            or not row.get("initial")
            or row.get("price") is None
        ):
            continue
        blocks = priced_blocks(t, row, ledger)
        if not controlled(row, blocks):
            continue
        model = Model(**row["model"])
        base = row["base"]
        if prior != (t - STEP, base):
            fixed = actual = State(*row["initial"])
        rate = model.kw * row["price"] / 400
        usual += model.effort(fixed, base, row["outside"]) * rate
        plan += model.effort(actual, row["target"], row["outside"]) * rate
        fixed = model.advance(fixed, base, row["outside"], row["sun"])
        actual = model.advance(actual, row["target"], row["outside"], row["sun"])
        relay += sum(b["cost"] for b in blocks)
        prior = t, base
        minutes += 15
        through = t + STEP
    if not minutes:
        return amounts(0, expected, None)
    return amounts(minutes, expected, through, usual, plan, relay)


def page(db, periods):
    start, end = periods[0][1], periods[-1][2]
    ledger = db.relay_ledger(start, end)
    by_day = defaultdict(list)
    i = 0
    for t, row in recorded(db, start, end):
        while i + 1 < len(periods) and t >= periods[i][2]:
            i += 1
        by_day[i].append((t, row))
    return [completed(by_day[j], ledger, a, b) for j, (_, a, b) in enumerate(periods)]


def upcoming(now, tz, data, active):
    """Split the current schedule at local midnight. Never sum overlapping forecasts."""
    day = datetime.fromtimestamp(now, tz).date()
    start = now // STEP * STEP
    midnight1 = midnight(day + timedelta(days=1), tz)
    midnight2 = midnight(day + timedelta(days=2), tz)
    if not active or data.get("status") != "controlling":
        return amounts(0, 0, None), amounts(0, 0, None)

    accepted = []
    for row in data.get("schedule") or ():
        if (
            row["at"] != start + STEP * len(accepted)
            or row["at"] >= midnight2
            or not all(
                isinstance(row.get(k), (int, float)) and isfinite(row[k])
                for k in ("cost", "static_cost", "price")
            )
        ):
            break
        accepted.append(row)

    def period(a, b):
        rows = [r for r in accepted if a <= r["at"] < b]
        expected = (b - a) // 60
        if not rows:
            return amounts(0, expected, None)
        return amounts(
            len(rows) * 15,
            expected,
            rows[-1]["at"] + STEP,
            fsum(r["static_cost"] for r in rows),
            fsum(r["cost"] for r in rows),
        )

    return period(start, midnight1), period(midnight1, midnight2)
