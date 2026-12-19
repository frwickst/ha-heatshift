"""Offline recovery study. Only read local traces and cached market/weather inputs."""

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from statistics import mean

from custom_components.heatshift.evidence import Calibration
from custom_components.heatshift.planner import Policy, discomfort
from custom_components.heatshift.recovery import candidate
from custom_components.heatshift.thermal import State
from tools.replay import load
from tools.winter import TZ, calibrate, inputs, price_stops

CASES = {
    "central": (1.0, 0.0, 0.05),
    "slow": (1.5, 0.0, 0.05),
    "cold": (1.0, -5.0, 0.05),
    "noisy": (1.0, 0.0, 0.10),
}


def run(task):
    folder, cache, index, settings, case = task
    inertia, cold, err = CASES[case]
    model, plant = calibrate(
        load(folder / f"zone{index}.csv"),
        json.loads((folder / "money.json").read_text())[index],
        inertia,
    )
    kw = settings["watts"] / 1000
    base = settings["base"]
    air = settings.get("air")
    plant = replace(plant, kw=kw, base=base, room=air)
    # A missing independent air history is supplied as an explicit scenario,
    # never silently treated as a measured room response.
    room = model.room
    if air is not None and settings.get("scenario_air"):
        room = (0.025 * (air - base + 3), 0.025, 0.01, 0.3, 0)
    model = replace(model, kw=kw, room=room if air is not None else None)
    policy = Policy(
        settings["low"],
        base,
        settings["high"],
        kind=settings["kind"],
        air_low=settings.get("air_low"),
        air_high=settings.get("air_high"),
        mild_eur=settings["mild_eur"],
    )
    cal = Calibration(tuple(settings["coeff"]), {}, {}, True) if settings.get("coeff") else None
    series, timing = inputs(cache, settings["fee"])
    if cold:
        series = [replace(x, outside=x.outside + cold) for x in series]
    stops = price_stops(series, 960)
    init = State(base, air)
    initial_heat = plant.demand
    for _ in range(96):
        init, initial_heat, _ = plant.advance(init, base, series[0], initial_heat)
    days = {}
    for x in series:
        days.setdefault(datetime.fromtimestamp(x.ts, TZ).date().isoformat(), []).append(x.price)
    dates = [d for d, v in days.items() for _ in v]
    spread = {d: max(v) - min(v) for d, v in days.items()}
    out = []
    for strategy in ("static", "timed", "shadow"):
        s = init
        heat = initial_heat
        queue = []
        previous = initial_heat
        age = 8
        last = base
        for i, x in enumerate(series):
            d = dates[i]
            if not i or d != dates[i - 1]:
                row = dict(
                    winter=dates[0][:4],
                    case=case,
                    zone=index,
                    method=strategy,
                    day=d,
                    spread=spread[d],
                    kwh=0.0,
                    eur=0.0,
                    outside_h=0.0,
                    below20_h=0.0,
                    degree_h=0.0,
                    cycles=0,
                    terminal=0.0,
                    active=0,
                )
                out.append(row)
            target = base
            if strategy == "timed":
                target = max(policy.low, min(policy.high, base + timing[x.ts]))
            elif strategy == "shadow":
                if not queue and last == base and age >= policy.minimum:
                    # Use only outdoor temperature known now and released prices.
                    horizon = [
                        replace(y, outside=x.outside) for y in series[i : min(stops[i], i + 96)]
                    ]
                    pick = (
                        candidate(
                            model,
                            s,
                            horizon,
                            policy,
                            cal=cal,
                            previous=previous,
                            age=age,
                            error=max(err * kw / 4, settings.get("mae") or 0),
                        )
                        if cal or "coeff" not in settings
                        else {}
                    )
                    queue = list(pick.get("targets", []))
                    row["cycles"] += bool(queue)
                if queue:
                    target = queue.pop(0)
                    if discomfort(s, policy):
                        target = base
                        queue.clear()
            row["active"] += target != base
            s, heat, energy = plant.advance(s, target, x, heat)
            age = age + 1 if target == last else 1
            last = target
            previous = energy * 4 / kw
            row["kwh"] += energy
            row["eur"] += energy * x.price / 100
            row["degree_h"] += discomfort(s, policy) / 4
            row["outside_h"] += (discomfort(s, policy) > 0) / 4
            air_reading = s.probe if policy.kind == "room" else s.air
            row["below20_h"] += 0.25 if air_reading is not None and air_reading < 20 else 0
        # Identical 24 h at base, charged at closing-day mean, plus remaining deficit.
        close = mean(days[dates[-1]]) / 100
        for _ in range(96):
            s, heat, energy = plant.advance(s, base, series[-1], heat)
            row["terminal"] += energy * close
        if strategy == "static":
            reference = s
        row["terminal"] += (
            max(0.0, reference.probe - s.probe, (reference.air or 0) - (s.air or 0))
            * kw
            * inertia
            / plant.gain
            * max(0, close)
        )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("settings", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("cache", nargs="+", type=Path)
    args = parser.parse_args()
    settings = json.loads(args.settings.read_text())
    tasks = [
        (args.folder, cache, i, z, c)
        for c in CASES
        for cache in args.cache
        for i, z in enumerate(settings)
    ]
    with ProcessPoolExecutor(max_workers=4) as pool, args.output.open("w") as file:
        for i, rows in enumerate(pool.map(run, tasks)):
            if not i:
                writer = csv.DictWriter(file, fieldnames=rows[0].keys())
                writer.writeheader()
            writer.writerows(rows)
            file.flush()


if __name__ == "__main__":
    main()
