"""Offline evaluation. Input is a five-minute Sample CSV or integration journal."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from custom_components.heatshift.planner import Policy, discomfort, make_slots, plan, simulate
from custom_components.heatshift.thermal import STEP, Sample, fit, initial, quarters, validate


def load(path):
    if path.suffix == ".sqlite":
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return [Sample(*r) for r in db.execute("SELECT * FROM samples ORDER BY ts")]
    with path.open() as f:
        samples = []
        for row in csv.DictReader(f):
            data = {k: (float(v) if v else None) for k, v in row.items() if k not in ("home", "ts")}
            samples.append(Sample(int(row["ts"]), **data))
        return samples


def replay(points, tz, base=None, schedule=None):
    rows = quarters(points)
    split = int(0.75 * len(rows))
    model = fit(rows[:split])
    if model is None:
        raise ValueError("Insufficient contiguous history")
    if base is None:
        base = round(2 * median(x.target for x in rows[:split])) / 2
    policy = Policy(base - 1, base, base + 1.5)
    quotes = {p.ts: p.price for p in points if p.price is not None and p.ts % STEP == 0}
    out = {
        "observations": len(points),
        "complete_quarters": len(rows),
        "base": base,
        "source": model.source,
        "two_hours": asdict(validate(rows)),
        "six_hours": asdict(validate(rows, horizon=24)),
    }
    # Receding horizon, resetting only at gaps. Freeze weather at each decision.
    counts = {"evaluated": 0, "boost": 0, "reduce": 0, "hold": 0, "switches": 0, "restarts": 0}
    variants = ["recorded", "flat", "adaptive"]
    if schedule:
        variants.append("same_base_schedule")
    stats = {
        key: {"duty_hours": 0.0, "cost_index": 0.0, "outside_degree_hours": 0.0} for key in variants
    }
    states = {}
    previous = None
    last_change = None
    for i in range(split, len(rows) - 1):
        p = rows[i]
        now = datetime.fromtimestamp(p.ts, tz)
        slots = make_slots(p.ts, quotes, p.outside, tz, limit_slots=96)
        if (now.hour, now.minute) < (14, 15):
            slots = [s for s in slots if datetime.fromtimestamp(s.ts, tz).date() == now.date()]
        day = now.date().isoformat()
        if len(slots) < 8 or rows[i + 1].ts - p.ts != STEP or (schedule and day not in schedule):
            previous = None
            continue
        if previous is None or previous + STEP != p.ts:
            counts["restarts"] += 1
            states = {k: initial(p, rows[i - 1]) for k in stats}
            last = base
            last_change = None
        hold = max(0, policy.minimum - (p.ts - last_change) // STEP) if last_change else 0
        decision = plan(model, states["adaptive"], slots, policy, previous=last, hold=hold)
        assert policy.low <= decision.target <= policy.high
        assert now.hour != 23 or decision.target <= base
        if decision.target != last:
            last_change = p.ts
            counts["switches"] += 1
        last = decision.target
        counts["evaluated"] += 1
        counts["boost" if last > base else "reduce" if last < base else "hold"] += 1
        actions = {"recorded": p.target, "flat": base, "adaptive": last}
        if schedule:
            windows = schedule[day]
            assert len(windows) == 8
            actions["same_base_schedule"] = base + sum(
                1.5 if k < 4 else -1
                for k, start in enumerate(windows)
                if start <= p.ts < start + 3600
            )
        for key, action in actions.items():
            next_states, u, cost = simulate(model, states[key], slots[:1], [action])
            states[key] = next_states[0]
            stats[key]["duty_hours"] += u
            stats[key]["cost_index"] += cost
            stats[key]["outside_degree_hours"] += 0.25 * discomfort(states[key], policy)
        previous = p.ts
    out.update(counts)
    out["simulated"] = {k: {m: round(v, 4) for m, v in row.items()} for k, row in stats.items()}
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--timezone", default="Europe/Helsinki")
    parser.add_argument("--base", type=float)
    parser.add_argument(
        "--schedule", type=Path, help="Local JSON day to eight unix-hour starts, cheap first"
    )
    args = parser.parse_args()
    schedule = json.loads(args.schedule.read_text()) if args.schedule else None
    for path in args.files:
        print(
            json.dumps(
                {
                    "zone": path.stem,
                    **replay(load(path), ZoneInfo(args.timezone), args.base, schedule),
                }
            ),
            flush=True,
        )
