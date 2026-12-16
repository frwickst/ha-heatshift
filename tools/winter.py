"""Offline matched winter simulation. Reads local traces and cached public data only."""

import argparse
import csv
import json
import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean, linear_regression, mean
from zoneinfo import ZoneInfo

from custom_components.heatshift.comparison import offsets
from custom_components.heatshift.energy import priced
from custom_components.heatshift.planner import Policy, Slot, plan
from custom_components.heatshift.savings import review_required
from custom_components.heatshift.tariff import choose, identify_response, opportunity, solve
from custom_components.heatshift.thermal import State, fit, limit, quarters
from tools.replay import load

TZ = ZoneInfo("Europe/Helsinki")
PRIMARY = ("static", "timed", "integration")
ECONOMIC = (
    "value",
    "dispatch",
    "verified",
    "reserve",
    "stretch",
    "wide",
    "charge",
    "shift",
    "buffer",
)
TWO_ZONES = ("stretch", "verified", "charge", "shift", "buffer")
EXPERIMENTS = ECONOMIC + (
    "peak_only",
    "selective",
    "storage",
    "savings",
    "local",
    "flex",
    "guarded",
)


def inputs(folder, fee=0):
    """Volton FI (EUR/MWh) and Open-Meteo hourly UTC. No fabricated gaps."""
    quotes = {}
    for path in sorted(folder.glob("????-??-??.json")):
        for x in json.loads(path.read_text())["rows"]:
            t = int(datetime.fromisoformat(x["mtu_start"]).timestamp())
            price = float(x["price_eur_mwh"]) / 10 * 1.255 + fee
            if t in quotes or t % 900 or not math.isfinite(price):
                raise ValueError(f"Bad price at {t}")
            minutes = 60 if t < int(datetime(2025, 10, 1, tzinfo=TZ).timestamp()) else 15
            if minutes == 60 and t % 3600:
                raise ValueError("Expected historical full hours")
            for stamp in range(t, t + minutes * 60, 900):
                quotes[stamp] = price
    if not quotes or sorted(quotes) != list(range(min(quotes), max(quotes) + 1, 900)):
        raise ValueError("Require uninterrupted quarter-hour prices")
    w = json.loads((folder / "weather.json").read_text())
    if w["utc_offset_seconds"] != 0:
        raise ValueError("Require UTC")
    outdoor = {
        int(datetime.fromisoformat(x).replace(tzinfo=UTC).timestamp()): float(y)
        for x, y in zip(w["hourly"]["time"], w["hourly"]["temperature_2m"], strict=True)
    }
    if not all(math.isfinite(v) for v in outdoor.values()):
        raise ValueError("Non-finite weather observation")
    timing = offsets(quotes, TZ)
    if timing.keys() != quotes.keys():
        raise ValueError("Incomplete local day")
    by_day = {}
    for t in sorted(quotes):
        dt = datetime.fromtimestamp(t, TZ)
        by_day.setdefault(dt.date(), []).append((t, dt.hour))
    rows = []
    for group in by_day.values():
        avg = fmean(quotes[t] for t, _ in group)
        for t, hour in group:
            rows.append(Slot(t, quotes[t], outdoor[t // 3600 * 3600], hour, day_average=avg))
    return rows, timing


@dataclass(frozen=True)
class Plant:
    """Independent thermal balance with delayed delivery and modulating duty."""

    base: float
    kw: float
    demand: float
    slope: float
    gain: float
    reference: float
    room: float | None
    inertia: float = 1.0

    def advance(self, s, target, x, heat, old_fraction=0.0, prior_duty=0.0):
        weather = self.demand * (self.reference - x.outside) * 0.55 / 22
        occupied = 0.014 * math.sin(2 * math.pi * (x.hour - 8) / 24) + 0.012 * math.sin(
            x.ts / 49000
        )
        loss = self.demand + weather + 0.036 * (s.probe - self.base) + occupied
        duty = limit(self.demand + weather * 0.8 + self.slope * (target - s.probe), 0, 1)
        duty = duty * (1 - old_fraction) + prior_duty * old_fraction
        delivered = 0.42 * heat + 0.58 * duty
        delta = (delivered - loss) * self.gain * 0.25 / self.inertia
        air = None
        change = 0.0
        if self.room is not None:
            equilibrium = (
                self.room
                + 0.55 * (s.probe - self.base)
                + 0.046 * (x.outside - self.reference)
                - occupied * 5
            )
            change = (equilibrium - s.air) * 0.08
            air = s.air + change
        return State(s.probe + delta, air, delta, change), delivered, duty * self.kw * 0.25


def calibrate(rows, info, inertia):
    rating = info["rating"]
    m = priced(fit(quarters(rows)), dict(demand=True), rating)
    idx = {x.ts: x for x in rows}
    pairs = []
    for t, x in idx.items():
        hour = [idx.get(t + j) for j in range(0, 3600, 300)]
        if t + 3600 in idx and all(r and r.demand is not None for r in hour):
            pairs.append(
                (
                    fmean(min(1, m.scale * r.demand) for r in hour),
                    idx[t + 3600].probe - x.probe,
                    x.target - x.probe,
                )
            )
    u, delta, gap = zip(*pairs, strict=True)
    room = [x.air for x in rows if x.air is not None]
    return m, Plant(
        info["base"],
        m.kw,
        mean(u),
        limit(linear_regression(gap, u).slope, 0.1, 0.6),
        limit(linear_regression(u, delta).slope, 0.4, 3),
        mean(x.outside for x in rows),
        mean(room) if room else None,
        inertia,
    )


def experiment(name, b, slots, s, offset):
    x = slots[0]
    if name == "peak_only":
        return b + min(0, offset)
    if name == "selective":
        return b + offset if abs(x.price - x.day_average) > 3 else b
    if name in ("local", "flex", "guarded"):
        # Look in both directions. A recent cheap period can justify discharging
        # at a peak even if the price stays high from now on.
        near = [v.price for v in slots[:25]]
        if name in ("local", "guarded"):
            center = mean(near) * 0.6 + x.day_average * 0.4
            if x.price > center + 1 and s.probe > b - 0.85:
                return b - 1
            if x.price < center - 1 and s.probe < b + 0.85 and x.hour != 23:
                return b + 1.5
            return b
        # Across tomorrow's publication boundary use the known horizon only.
        future = mean(near)
        ref = 0.55 * future + 0.45 * x.day_average
        spread = max(0.75, abs(ref) * 0.1)
        if x.price > ref + spread and s.probe > b - 0.9:
            return b - 1
        if x.price < ref - spread and s.probe < b + 0.9 and x.hour != 23:
            return b + 1.5
        return b
    # Discount prices further away to reflect standing losses in the slab.
    forward = [x.price + (v.price - x.price) * (0.95**j) for j, v in enumerate(slots[:25])]
    high = mean(sorted(forward)[-4:])
    low = mean(sorted(forward)[:4])
    if s.probe > b - 0.6 and x.price - low > 3 and x.price >= x.day_average:
        return b - 1
    if x.hour != 23 and s.probe < b + 0.6 and high - x.price > 4 and x.price <= low + 1.5:
        return b + 1
    return b


def price_stops(series, arrival=855, publications=None):
    """Exclusive end of published prices at each decision, in Helsinki time.

    Publication records are absolute timestamps keyed by the date being priced.
    Missing records in an explicitly supplied table mean no early access.
    """
    dates = [datetime.fromtimestamp(x.ts, TZ) for x in series]
    end = {dt.date(): i + 1 for i, dt in enumerate(dates)}
    ends = []
    for i, dt in enumerate(dates):
        stop = end[dt.date()]
        if stop < len(series):
            day = dates[stop].date()
            known = (
                dt.hour * 60 + dt.minute >= arrival
                if publications is None
                else series[i].ts >= publications.get(day.isoformat(), float("inf"))
            )
            if known:
                stop = end[day]
        ends.append(stop)
    return ends


def simulate_zone(task):
    folder, cache, index, out, fee, inertia, methods, arrival, publications, delay = task
    info = json.loads((folder / "money.json").read_text())[index]
    rows = load(folder / f"zone{index}.csv")
    model, plant = calibrate(rows, info, inertia)
    response = identify_response(rows, model.kw, model.scale, False)
    series, timing = inputs(cache, fee)
    b = plant.base
    p = Policy(
        b - 1,
        b,
        b + 1.5,
        kind="room" if info.get("ambient", index == 4) else "floor",
        air_low=18 if plant.room is not None else None,
        air_high=24 if plant.room is not None else None,
    )
    days = [datetime.fromtimestamp(x.ts, TZ).date().isoformat() for x in series]
    stops = price_stops(series, arrival, publications)
    standard = p
    for name in methods:
        p = standard
        if name == "savings" and (p.kind == "floor" and (plant.room is None or plant.room < 18)):
            continue
        s = State(b, plant.room)
        heat = plant.demand
        prior_duty = plant.demand
        last = b
        eligible = info.get("trust_air", index != 3) and (
            p.kind == "room" or (plant.room is not None and plant.room >= 18)
        )
        if name == "wide" or (name == "stretch" and eligible):
            p = replace(
                p,
                low=b - 2 if p.kind == "floor" else 20.0,
                high=b + 2.5 if p.kind == "floor" else 24.0,
            )
        if name == "charge" and eligible:
            p = replace(p, low=b - 0.5, high=b + 2.5 if p.kind == "floor" else 24.0)
        if name == "shift" and eligible:
            p = replace(p, high=b + 2.5 if p.kind == "floor" else 24.0)
        if name == "buffer" and eligible:
            p = replace(
                p,
                low=b - 3.5 if p.kind == "floor" else 19.0,
                high=b + 2.5 if p.kind == "floor" else 24.0,
            )
        published = -1
        table = {}
        changes = 0
        next_change = 0
        with (out / f"{index}-{name}.csv").open("w") as file:
            writer = csv.writer(file)
            writer.writerow(
                ("at", "day", "price", "outside", "target", "probe", "air", "kwh", "eur")
            )
            for i, x in enumerate(series):
                stop = min(i + 96, stops[i])
                future = series[i:stop]
                target = b
                if i == 0 or days[i] != days[i - 1]:
                    changes = 0
                if name in ECONOMIC:
                    if not response and (name not in TWO_ZONES or eligible):
                        raise ValueError(f"No valid duty response for zone {index}")
                    if name in TWO_ZONES and not eligible:
                        target = b + timing[x.ts]
                    elif stops[i] != published:
                        published = stops[i]
                        # Reveal market prices only. Future measured weather stays in the plant.
                        known = [
                            Slot(y.ts, y.price, x.outside, y.hour) for y in series[i:published]
                        ]
                        if name == "value":
                            table = {
                                y.ts: v
                                for y, v in zip(
                                    known,
                                    opportunity([y.price for y in known], response),
                                    strict=True,
                                )
                            }
                        else:
                            table = solve(response, known, p)
                    if name not in TWO_ZONES or eligible:
                        observed = s if eligible else replace(s, air=None)
                        if name == "value":
                            if table[x.ts] > x.price and x.hour != 23 and s.probe < b + 1.4:
                                target = b + 1.5
                            elif table[x.ts] < x.price and s.probe > b - 0.9:
                                target = b - 1
                        else:
                            target = choose(table[x.ts], observed, p, x)
                            if (
                                name == "reserve"
                                and i < next_change
                                and not (last > b and x.hour == 23)
                            ):
                                target = last
                elif name == "timed":
                    target = b + timing[x.ts]
                elif name in ("integration", "savings") and len(future) >= 8:
                    known = [
                        Slot(y.ts, y.price, x.outside, y.hour, day_average=y.day_average)
                        for y in future
                    ]
                    profile = "savings" if name == "savings" else "balanced"
                    decision = plan(model, s, known, p, profile, last, max(0, next_change - i))
                    target = (
                        b
                        if profile == "savings" and review_required(p, s, decision)
                        else decision.target
                    )
                elif name in EXPERIMENTS and name != "savings":
                    target = experiment(name, b, future, s, timing[x.ts])
                    if (
                        name in ("flex", "guarded")
                        and i < next_change
                        and not (last > b and x.hour == 23)
                    ):
                        target = last
                    if name == "guarded":
                        # Leave zones with unknown or inconsistent air on their existing schedule.
                        if p.kind == "floor" and (plant.room is None or plant.room < 18):
                            target = b + timing[x.ts]
                        else:
                            air = s.probe if p.kind == "room" else s.air
                            if air < 20.35:
                                target = b if x.hour == 23 else b + 1
                            elif air >= 22:
                                target = min(target, b)
                            elif s.probe <= b - 0.8 or s.probe >= b + 1:
                                target = b
                if target != last:
                    changes += 1
                    if changes > 96:
                        raise ValueError("Too many target changes in one day")
                    next_change = i + (2 if name in ("guarded", "reserve") else p.minimum)
                last = target
                s, heat, kwh = plant.advance(s, target, x, heat, delay / 15, prior_duty)
                prior_duty = (kwh * 4 / plant.kw - prior_duty * delay / 15) / (1 - delay / 15)
                writer.writerow(
                    (
                        x.ts,
                        days[i],
                        x.price,
                        x.outside,
                        target,
                        s.probe,
                        s.air,
                        kwh,
                        kwh * x.price / 100,
                    )
                )
        print(index, name, "done", flush=True)
    return plant


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--fee", type=float, default=0.0)
    parser.add_argument("--inertia", type=float, default=1.0)
    parser.add_argument(
        "--methods", nargs="+", choices=PRIMARY + EXPERIMENTS, default=PRIMARY + EXPERIMENTS
    )
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument(
        "--arrival", type=int, default=855, help="Local minutes after midnight. 855 means 14:15"
    )
    parser.add_argument(
        "--publications", type=Path, help="JSON of delivery date to publication Unix timestamp"
    )
    parser.add_argument(
        "--delay",
        type=int,
        choices=range(0, 15),
        default=0,
        help="Minutes of previous thermostat duty carried into this quarter",
    )
    args = parser.parse_args()
    if not 0 <= args.arrival <= 1440:
        parser.error("Invalid local publication minute")
    pubs = json.loads(args.publications.read_text()) if args.publications else None
    if not math.isfinite(args.fee):
        parser.error("Use a finite fee")
    if args.inertia <= 0 or not math.isfinite(args.inertia):
        parser.error("Use positive thermal inertia")
    args.out.mkdir(parents=True, exist_ok=True)
    count = len(json.loads((args.folder / "money.json").read_text()))
    with ProcessPoolExecutor(args.workers) as pool:
        results = list(
            pool.map(
                simulate_zone,
                [
                    (
                        args.folder,
                        args.cache,
                        i,
                        args.out,
                        args.fee,
                        args.inertia,
                        args.methods,
                        args.arrival,
                        pubs,
                        args.delay,
                    )
                    for i in range(count)
                ],
            )
        )
    print(results)


if __name__ == "__main__":
    main()
