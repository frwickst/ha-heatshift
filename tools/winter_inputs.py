"""Download Finnish prices and regional weather only. Never reads household data."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path


def download(url, path):
    if path.exists():
        return
    data = subprocess.check_output(["curl", "-fsSL", "--retry", "3", "--max-time", "40", url])
    json.loads(data)
    path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--latitude", type=float, default=60.17)
    parser.add_argument("--longitude", type=float, default=24.94)
    opts = parser.parse_args()
    if not (-90 <= opts.latitude <= 90 and -180 <= opts.longitude <= 180):
        parser.error("Use valid regional weather coordinates")
    folder = opts.folder
    folder.mkdir(exist_ok=True, parents=True)
    start = date(opts.year, 12, 1)
    end = date(opts.year + 1, 3, 31)

    def fetch(i):
        d = start + timedelta(days=i)
        download(
            f"https://public-data.volton.energy/v1/day-ahead-spot-fi/{d}.json", folder / f"{d}.json"
        )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, range((end - start).days + 1)))
    download(
        "https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={opts.latitude}&longitude={opts.longitude}"
        f"&start_date={start - timedelta(days=1)}&end_date={end}&hourly=temperature_2m&timezone=UTC",
        folder / "weather.json",
    )


if __name__ == "__main__":
    main()
