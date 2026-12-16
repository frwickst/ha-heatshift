"""Historical clock-based benchmark for offline simulation only."""

from datetime import datetime, timedelta
from functools import lru_cache

from custom_components.heatshift.thermal import STEP


@lru_cache(maxsize=32)
def windows(values):
    """Match the four plus four rolling one-hour windows, with earliest ties."""
    ticks = [round(v * 1_000_000) for v in values]

    def best(n, sign, blocked=()):
        previous = [(0, ())] * (n + 1)
        for _ in range(4):
            layer = [None]
            for stop in range(1, n + 1):
                choice = layer[-1]
                i = stop - 4
                if i >= 0 and previous[i] is not None and all(abs(i - j) >= 4 for j in blocked):
                    cost, starts = previous[i]
                    candidate = (cost + sign * sum(ticks[i:stop]), starts + (i,))
                    if choice is None or candidate < choice:
                        choice = candidate
                layer.append(choice)
            previous = layer
        if not previous[-1]:
            raise ValueError("Incomplete day")
        return previous[-1][1]

    cheap = best(len(ticks) - 4, 1)
    return cheap + best(len(ticks), -1, cheap)


def offsets(quotes, tz):
    """Only rank a complete local day. Missing prices never become cheap hours."""
    result = {}
    days = {datetime.fromtimestamp(t, tz).date() for t in quotes}
    for day in days:
        start = datetime.combine(day, datetime.min.time(), tz)
        stamps = range(int(start.timestamp()), int((start + timedelta(days=1)).timestamp()), STEP)
        if not all(t in quotes and quotes[t] is not None for t in stamps):
            continue
        result.update(dict.fromkeys(stamps, 0.0))
        for k, i in enumerate(windows(tuple(quotes[t] for t in stamps))):
            for t in stamps[i : i + 4]:
                result[t] = 1.5 if k < 4 else -1.0
    return result
