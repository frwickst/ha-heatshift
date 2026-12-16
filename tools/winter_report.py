"""Build a self-contained offline explorer and compact daily CSV from winter runs."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from .winter import EXPERIMENTS, PRIMARY


def summary(path, room, include_air=True, base=None):
    result = defaultdict(lambda: [0.0] * 7)
    prior = base
    previous_ts = None
    with path.open() as file:
        for x in csv.DictReader(file):
            ts = int(x["at"])
            if previous_ts is not None and ts != previous_ts + 900:
                raise ValueError(f"Missing interval in {path}")
            previous_ts = ts
            a = result[x["day"]]
            a[0] += float(x["eur"])
            a[1] += float(x["kwh"])
            a[2] += int(prior is not None and prior != float(x["target"]))
            prior = float(x["target"])
            temp = x["probe"] if room else x["air"]
            if include_air and temp:
                a[3] += 0.25
                a[4] += 0.25 * float(temp)
                a[5] += 0.25 * (float(temp) < 20)
                a[6] += 0.25 * (float(temp) < 18)
    return {d: [round(x, 7) for x in record] for d, record in result.items()}


def build(root, scenarios, name="Winter"):
    zones = json.loads((root / "money.json").read_text())
    data = {"zones": [z["name"] for z in zones], "runs": {}}
    with (root / f"{name}-daily.csv").open("w") as out:
        writer = csv.writer(out)
        writer.writerow(
            (
                "scenario",
                "method",
                "zone",
                "date",
                "eur",
                "kwh",
                "target_changes",
                "air_hours",
                "air_degree_hours",
                "hours_below_20",
                "hours_below_18",
            )
        )
        for key in scenarios:
            runs = data["runs"][key] = {}
            dates = None
            for method in PRIMARY + EXPERIMENTS + ("existing_mix",):
                paths = [root / key / f"{i}-{method}.csv" for i in range(len(zones))]
                if method == "existing_mix":
                    if "savings" not in runs:
                        continue
                    paths = [root / key / f"{i}-savings.csv" for i in range(len(zones))]
                if method not in PRIMARY and not any(p.exists() for p in paths):
                    continue
                summaries = runs[method] = []
                for i, path in enumerate(paths):
                    if method == "existing_mix":
                        records = runs["savings" if path.exists() else "timed"][i]
                    elif method == "savings" and not path.exists():
                        records = runs["integration"][i]
                    else:
                        records = summary(
                            path,
                            zones[i].get("ambient", i == 4),
                            zones[i].get("trust_air", i != 3),
                            zones[i]["base"],
                        )
                    if dates is None:
                        dates = list(records)
                    if list(records) != dates:
                        raise ValueError(f"Unmatched dates in {path}")
                    summaries.append(records)
                    for day, v in records.items():
                        writer.writerow([key, method, zones[i]["name"], day, *v])
    source = Path(__file__).with_name("winter.html").read_text()
    encoded = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    (root / f"{name}.html").write_text(source.replace("__RUNS__", encoded))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("scenarios", nargs="+")
    parser.add_argument("--name", default="Winter")
    args = parser.parse_args()
    build(args.folder, args.scenarios, args.name)
