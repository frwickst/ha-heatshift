"""Matched prices, no look-ahead at runtime and no double-counted estimates."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.heatshift.comparison import (
    forecast,
    offsets,
    record,
    recorded,
    totals,
    windows,
)
from custom_components.heatshift.energy import projection
from custom_components.heatshift.planner import plan
from custom_components.heatshift.storage import Journal

from .test_savings import MODEL, START, ZONE, horizon

TZ = ZoneInfo("Europe/Helsinki")


@pytest.mark.parametrize("date,n", [("2026-03-29", 92), ("2026-12-01", 96), ("2026-10-25", 100)])
def test_complete_finnish_days_only(date, n):
    day = datetime.fromisoformat(date).replace(tzinfo=TZ)
    prices = {
        t: 4.0 for t in range(int(day.timestamp()), int((day + timedelta(days=1)).timestamp()), 900)
    }
    assert len(prices) == n
    prices[max(prices)] = -100.0
    o = offsets(prices, TZ)
    assert list(o.values()).count(1.5) == list(o.values()).count(-1.0) == 16
    assert o[max(o)] != 1.5
    prices.pop(min(prices))
    assert offsets(prices, TZ) == {}


def test_quarter_starts_and_tie_breaks():
    v = [8] * 96
    v[1:17] = [0] * 16
    v[71:87] = [50] * 16
    assert windows(tuple(v)) == (1, 5, 9, 13, 71, 75, 79, 83)
    assert windows((2,) * 96) == tuple(range(0, 32, 4))


def test_matched_static_is_independent_of_setbacks_and_incomplete_day():
    from dataclasses import replace

    slots = [replace(x, away=True) for x in horizon([5] * 24)]
    d = plan(MODEL, START, slots, ZONE, "balanced")
    a = projection(MODEL, START, slots, d, ZONE, "balanced")
    forecast(MODEL, START, slots, ZONE, a, {})
    assert "timed_cost" not in a and a["static_cost"] != a["baseline_cost"]
    forecast(MODEL, START, slots, ZONE, a, {s.ts: 0 for s in slots})
    assert a["timed_cost"] == a["static_cost"]
    assert a["vs_timed"] == pytest.approx(a["timed_cost"] - a["cost"])


def test_quarter_journal(tmp_path):
    db = Journal(tmp_path / "lab.db")
    db.init({"kind": "room"})
    slots = horizon([8, -4, 9, 6])
    row = dict(target=20, timed_target=22)

    def save(i, action=row, off=None):
        record(db, 900 * (i + 1), TZ, MODEL, START, slots[i], 21, action, "balanced", off)

    save(0)
    save(0, dict(target=24, timed_target=24))
    save(1, off=START)
    save(3)
    assert not recorded(db, 900, 1799)
    pairs = recorded(db, 900, 4500)
    assert len(pairs) == 3 and pairs[0][1]["plan"] < pairs[0][1]["static"]
    assert pairs[1][1]["plan"] == 0 and pairs[1][1]["timed"] < 0
    assert pairs[2][1]["plan"] == pytest.approx(pairs[0][1]["plan"] * 6 / 8)
    assert totals(pairs)["comparison_minutes"] == 45
    assert totals(pairs)["vs_timed"] == pytest.approx(sum(a["timed"] - a["plan"] for _, a in pairs))
    assert totals([]) == dict(comparison_minutes=0)
