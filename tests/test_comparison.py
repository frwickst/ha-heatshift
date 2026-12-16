"""Matched prices, no look-ahead at runtime and no double-counted estimates."""

from zoneinfo import ZoneInfo

import pytest

from custom_components.heatshift.comparison import (
    forecast,
    record,
    recorded,
    totals,
)
from custom_components.heatshift.energy import projection
from custom_components.heatshift.planner import plan
from custom_components.heatshift.storage import Journal

from .test_savings import MODEL, START, ZONE, horizon

TZ = ZoneInfo("Europe/Helsinki")


def test_matched_static_is_independent_of_setbacks_and_incomplete_day():
    from dataclasses import replace

    slots = [replace(x, away=True) for x in horizon([5] * 24)]
    d = plan(MODEL, START, slots, ZONE, "balanced")
    a = projection(MODEL, START, slots, d, ZONE, "balanced")
    forecast(MODEL, START, slots, ZONE, a)
    assert a["static_cost"] != a["baseline_cost"]
    assert a["vs_static"] == pytest.approx(a["static_cost"] - a["cost"])
    assert "timed_cost" not in a


def test_quarter_journal(tmp_path):
    db = Journal(tmp_path / "lab.db")
    db.init({"kind": "room"})
    slots = horizon([8, -4, 9, 6])
    row = dict(target=20)

    def save(i, action=row, off=None):
        record(db, 900 * (i + 1), TZ, MODEL, START, slots[i], 21, action, "balanced", off)

    save(0)
    save(0, dict(target=24))
    save(1, off=START)
    save(3)
    assert not recorded(db, 900, 1799)
    pairs = recorded(db, 900, 4500)
    assert len(pairs) == 3 and pairs[0][1]["plan"] < pairs[0][1]["static"]
    assert pairs[1][1]["plan"] == 0 and pairs[1][1]["static"] < 0
    assert pairs[2][1]["plan"] == pytest.approx(pairs[0][1]["plan"] * 6 / 8)
    assert totals(pairs)["comparison_minutes"] == 45
    assert totals(pairs)["vs_static"] == pytest.approx(
        sum(a["static"] - a["plan"] for _, a in pairs)
    )
    assert totals([]) == dict(comparison_minutes=0)
