"""Deterministic unit scenarios complement the private recorder replay."""

from dataclasses import replace
from datetime import datetime, timezone
from math import nan
from zoneinfo import ZoneInfo

import pytest

from custom_components.heatshift.inputs import weather_points
from custom_components.heatshift.planner import (
    Policy,
    Slot,
    make_slots,
    plan,
    prices,
)
from custom_components.heatshift.storage import Journal
from custom_components.heatshift.thermal import Sample, State, fit, number, quarters, validate

from .test_lab import stamps, synthetic

NOW = 1796439600
P = Policy(22.5, 23.5, 25.0)
S = State(23.5, None)
M = fit(quarters(synthetic(NOW)))


def slots(values, h=12):
    return [Slot(NOW + i * 900, v, 0.0, (h + i // 4) % 24) for i, v in enumerate(values)]


@pytest.mark.parametrize("unit,factor", [("EUR/kWh", 100), ("€/MWh", 0.1), ("c/kWh", 1)])
def test_prices(unit, factor):
    p = prices(
        {"raw_today": stamps(NOW, [-1.0, 0.0]), "raw_tomorrow": stamps(NOW + 1800, [3])}, unit, 1
    )
    assert list(p.values()) == pytest.approx([1 - factor, 1.0, 1 + 3 * factor])
    assert not prices({"raw_today": stamps(NOW, [2])}, "SEK/kWh")
    assert not prices({"raw_today": stamps(NOW, [1]) + stamps(NOW, [3])}, unit)
    assert not prices({"raw_today": [{}, None, {"start": True}]}, unit)


def test_dst_and_holes():
    tz = ZoneInfo("Europe/Helsinki")
    for date, unique in (("2026-10-25T00:00:00", 100), ("2026-03-29T00:00:00", 92)):
        ts = int(datetime.fromisoformat(date).replace(tzinfo=tz).timestamp())
        raw = stamps(ts, range(unique))
        quotes = prices({"raw_today": raw}, "c/kWh")
        s = make_slots(ts, quotes, 0.0, tz, limit_slots=110)
        assert [x.price for x in s] == list(range(unique))
        assert s[0].hour == 0 and s[-1].hour == 23
        del quotes[ts + 9 * 900]
        assert len(make_slots(ts, quotes, 0.0, tz)) == 9


def test_forecast():
    dt = datetime.fromtimestamp(NOW, timezone.utc).isoformat()
    f = weather_points(
        [{"datetime": dt, "temperature": -13, "uv_index": 2}, {"datetime": "broken"}]
    )
    s = make_slots(NOW, prices({"raw_today": stamps(NOW, [1] * 10)}, "c/kWh"), 2.0, timezone.utc, f)
    assert (s[0].outside, s[0].sun) == (-13, 2)
    assert s[4].outside == 2


def test_no_activity_on_flat_days():
    assert set(plan(M, S, slots([7.0] * 36), P).path) == {23.5}
    assert set(plan(M, S, slots([-7.0] * 36), P).path) == {23.5}


def test_negative_before_spike_and_limits():
    s = slots([-10] * 8 + [40] * 12 + [5] * 20)
    d = plan(M, S, s, P)
    assert max(d.path[:8]) > P.base
    assert min(d.path[8:20]) < P.base
    assert d.cost < d.baseline_cost
    assert all(P.low <= a <= P.high and a % 0.5 == 0 for a in d.path)


def test_whole_degree_step_and_late_night():
    policy = Policy(20, 21, 23, step=1)
    d = plan(M, State(21, None), slots([-10] * 4 + [50] * 8 + [5] * 8, 23), policy)
    assert max(d.path[:4]) <= 21
    assert all(a.is_integer() if isinstance(a, float) else True for a in d.path)


def test_away_night_and_cap():
    s = slots([12] * 12)
    assert plan(M, S, s, P, "away").target == 22.5
    assert plan(M, S, [replace(x, setback=0.5) for x in s], P).target == 23.0
    s[0] = replace(s[0], guarded=True)
    assert plan(M, S, s, P).target < P.base
    assert plan(M, State(21.0, None), s, P).target >= P.base
    assert plan(M, State(26.0, None), s, P).target <= P.base


def test_fitting_and_quality():
    q = quarters(synthetic(NOW))
    assert fit(q[:40]) is None
    assert validate(q).ready
    assert not validate([replace(x, target=23.5) for x in q]).ready
    assert fit([replace(x, watts=1) for x in q], 950).source == "demand"
    assert fit([replace(x, watts=x.demand * 950) for x in q], 950).source == "meter"
    assert not validate(q[::2]).ready
    assert number(nan) is None and number("unavailable") is None
    assert not quarters(synthetic(NOW)[:2])
    assert M.room is None and M.duty is not None


def test_journal_retention_and_reset(tmp_path):
    db = Journal(tmp_path / "local.sqlite")
    db.init({"key": "v1"})
    p = Sample(NOW, 23, 24, 1)
    db.append([p], NOW)
    db.append([replace(p, probe=24)], NOW)
    assert len(db.samples(NOW)) == 1 and db.samples(NOW)[0].probe == 24
    db.init({"key": "v2"})
    assert not db.samples(NOW)
    db.append([replace(p, ts=NOW + 300)], NOW + 300)
    assert len(db.samples(NOW + 300)) == 1
    db.append([], NOW + 405 * 86400)
    assert not db.samples(NOW + 405 * 86400, 500)
    db.remove()
    assert not db.path.exists()


def test_native_datetime_quotes():
    rows = stamps(NOW, [4])
    for key in ["start", "end"]:
        rows[0][key] = datetime.fromisoformat(rows[0][key])
    assert prices({"raw_today": rows}, "c/kWh") == {NOW: 4.0}
