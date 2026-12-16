"""Attribute a winter bill difference to kWh and purchase timing, one circuit at a time.

Run `python -m tools.winter_costs OUTPUT [--candidate stretch]` on a directory
of winter.py interval files. Prices are c/kWh. All reported costs are euros.
"""

import argparse
import csv
import json
from contextlib import ExitStack
from dataclasses import asdict, dataclass, fields
from math import fsum, isclose, isfinite
from pathlib import Path


@dataclass(frozen=True)
class Day:
    reference_kwh: float
    reference_eur: float
    candidate_kwh: float
    candidate_eur: float


@dataclass(frozen=True)
class Comparison:
    reference_eur: float
    candidate_eur: float
    saving_eur: float
    volume_eur: float
    between_days_eur: float
    within_day_eur: float
    unmatched_eur: float


def attribute(days: list[Day]) -> Comparison:
    """Hold the reference price per kWh constant, first by season and then by day.

    A circuit with no reference consumption has no reference unit price. Neither
    that cost nor the timing on days without reference heat is called a saving
    from shifting. A negative component means an added cost.
    """
    if not days:
        raise ValueError("No matching days")
    for day in days:
        for energy, cost in (
            (day.reference_kwh, day.reference_eur),
            (day.candidate_kwh, day.candidate_eur),
        ):
            if not (isfinite(energy) and isfinite(cost)) or energy < 0 or (not energy and cost):
                raise ValueError("Inconsistent daily energy or cost")

    kwh = fsum(d.reference_kwh for d in days)
    paid = fsum(d.reference_eur for d in days)
    new = fsum(d.candidate_eur for d in days)
    if not kwh:
        return Comparison(paid, new, paid - new, 0, 0, 0, -new)

    season_rate = paid / kwh
    volume = season_rate * (kwh - fsum(d.candidate_kwh for d in days))
    between, within, unmatched = [], [], []
    for day in days:
        repriced = day.candidate_kwh * season_rate
        if not day.reference_kwh:
            unmatched.append(repriced - day.candidate_eur)
            continue
        daily = day.reference_eur * day.candidate_kwh / day.reference_kwh
        between.append(repriced - daily)
        within.append(daily - day.candidate_eur)
    parts = volume, fsum(between), fsum(within), fsum(unmatched)
    if not isclose(fsum(parts), paid - new, abs_tol=1e-8):
        raise ArithmeticError("Cost attribution did not reconcile")
    return Comparison(paid, new, paid - new, *parts)


def compare(directory: Path, candidate: str) -> dict:
    """Require the same dates, consecutive quarters, tariffs and zones for all policies."""
    names = tuple(dict.fromkeys(("static", "timed", "integration", candidate)))
    files = sorted(directory.glob("[0-9]*-timed.csv"))
    if not files:
        raise ValueError("No timed reference files")
    zones = {}
    common = None
    for path in files:
        zone = path.name.removesuffix("-timed.csv")
        if not zone.isdecimal():
            raise ValueError(f"Invalid circuit number {zone}")
        days = {label: {} for label in names}
        axis = []
        with ExitStack() as stack:
            readers = [
                csv.DictReader(stack.enter_context((directory / f"{zone}-{label}.csv").open()))
                for label in names
            ]
            for rows in zip(*readers, strict=True):
                ts = int(rows[0]["at"])
                date = rows[0]["day"]
                price = float(rows[0]["price"])
                if ts % 900 or (axis and ts != axis[-1][0] + 900):
                    raise ValueError(f"Missing or misaligned quarter at {ts}")
                axis.append((ts, date, price))
                for label, row in zip(names, rows, strict=True):
                    if (int(row["at"]), row["day"], float(row["price"])) != axis[-1]:
                        raise ValueError(f"Unmatched timestamp or price at {ts}")
                    kwh, cost = float(row["kwh"]), float(row["eur"])
                    if not all(map(isfinite, (kwh, cost, price))) or kwh < 0:
                        raise ValueError(f"Invalid measurement at {ts}")
                    if not isclose(kwh * price / 100, cost, abs_tol=1e-8):
                        raise ValueError(f"Cost mismatch at {ts}")
                    total = days[label].setdefault(date, [0.0, 0.0])
                    total[0] += kwh
                    total[1] += cost
        if common is not None and common != axis:
            raise ValueError(f"Circuit {zone} covers different intervals or prices")
        common = axis
        zones[zone] = {
            label: asdict(attribute([Day(*ref, *values[d]) for d, ref in days["timed"].items()]))
            for label, values in days.items()
        }
    totals = {
        label: {
            field.name: fsum(z[label][field.name] for z in zones.values())
            for field in fields(Comparison)
        }
        for label in names
    }
    return {"reference": "timed", "totals": totals, "zones": zones}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--candidate", default="integration")
    args = parser.parse_args()
    print(json.dumps(compare(args.directory, args.candidate), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
