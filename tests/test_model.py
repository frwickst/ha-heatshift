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


@pytest.fixture
def floor_model():
    from custom_components.heatshift.thermal import Model

    return Model(
        (0.009, 0.125, 0.073, 0.4, 0.007, 0),
        (0.001, 0.027, 0.031, 0, 0),
        (0.115, 0.177, 0.09, 0),
        "demand",
        800,
        scale=2.5,
        kw=2,
    )


@pytest.mark.parametrize("hold", [1, 2, 3])
def test_short_hold_does_not_exempt_tomorrow_from_recovery(floor_model, hold):
    from custom_components.heatshift.planner import simulate

    policy = Policy(23, 24, 25.5, air_low=19, air_high=24, kind="floor")
    initial = State(24, 22.1)
    prices = (
        [15, 14, 12, 11] * 4 + [13, 12, 11, 10] * 8 + [14, 13, 12, 11] * 12 + [12, 11, 10, 9] * 4
    )
    series = [replace(x, outside=4) for x in slots(prices, 20)]
    d = plan(floor_model, initial, series, policy, previous=23.5, hold=hold)
    usual, _, cost = simulate(floor_model, initial, series, [24] * len(series))
    assert d.path[:hold] == (23.5,) * hold
    assert d.baseline_cost == pytest.approx(cost)
    assert d.states[-1].probe >= usual[-1].probe - 0.15
    assert d.states[-1].air >= usual[-1].air - 0.1
    assert 24 in d.path[-96:]


def test_recovery_keeps_forced_targets_and_protections(floor_model):
    p = Policy(23, 24, 25.5, kind="floor")
    series = slots([15] * 8 + [5] * 16)
    state = State(24, None)
    short = plan(floor_model, state, series[:2], p, previous=23.5, hold=3)
    assert short.path == (23.5, 23.5)
    guarded = [replace(series[0], guarded=True), *series[1:]]
    assert plan(floor_model, state, guarded, p, previous=25, hold=2).target == p.low
    cold = plan(floor_model, State(22.5, None), guarded, p, previous=23, hold=2)
    assert cold.target == p.high
    drying = [replace(series[0], drying=True, external=True), *series[1:]]
    assert plan(floor_model, state, drying, p, previous=23, hold=2).target == p.base


def test_recover_peak_without_end_debt(floor_model):
    from custom_components.heatshift.planner import simulate

    model = floor_model
    s = State(24.1, 21.94)
    policy = Policy(23, 24, 25.5, air_low=19, air_high=24, kind="floor")
    series = [
        replace(x, outside=3, drying=i < 4, external=i < 4)
        for i, x in enumerate(slots([10] * 32 + [20] * 36 + [27] * 20 + [17] * 16, 22))
    ]
    d = plan(model, s, series, policy)
    usual, _, _ = simulate(model, s, series, [24] * len(series))
    assert d.cost < d.baseline_cost
    assert min(d.path[68:88]) < 24
    assert set(d.path[:4]) == {24}
    assert all(t <= 24 for t, slot in zip(d.path, series, strict=True) if slot.hour == 23)
    assert d.states[-1].probe >= usual[-1].probe - 0.15
    assert d.states[-1].air >= usual[-1].air - 0.1
    assert all(19 <= x.air <= 24 and 23 <= x.probe <= 25.5 for x in d.states)


def test_duty_checks_out_of_sample_weather_signal():
    from custom_components.heatshift.thermal import fit_duty

    rows = [((1.0, 0.0, 0.0, 0.0, v), 0.4 + 0.12 * v) for v in [-1, 0, 1] * 80]
    assert len(fit_duty(rows)) == 5
    assert len(fit_duty(rows[:100])) == 4
    assert len(fit_duty([(x, 0.4) for x, _ in rows])) == 4


def test_forecast_matches_closed_intervals_only(tmp_path):
    import json

    from custom_components.heatshift.comparison import forecast_check

    db = Journal(tmp_path / "journal")
    db.init({})
    ts = NOW // 900 * 900
    db.append(
        [Sample(ts, 23, 23, 0, 20), Sample(ts + 7200, 23.1, 23, 0, 20.2)],
        ts,
        {"predicted": 23.3, "air_predicted": 20.1},
    )
    with db.connect() as conn:
        for i in range(2):
            conn.execute(
                "INSERT INTO comparisons VALUES (?,?)",
                (
                    ts + i * 900,
                    json.dumps(
                        {
                            "forecast_energy": 0.12,
                            "issued": {"control": True, "at": ts + i * 900 + 12},
                            "target": 23,
                        }
                    ),
                ),
            )
        for i in range(6):
            conn.execute(
                "INSERT INTO relay_blocks VALUES (?,?)",
                (
                    ts + i * 300,
                    json.dumps({"energy": 0.05, "supervised": i != 5, "acknowledged": 23}),
                ),
            )
    check = forecast_check(db, ts + 7200)
    assert check["count"] == 1
    assert check["probe"] == pytest.approx(0.2)
    assert check["air"] == pytest.approx(0.1)
    assert check["matched_minutes"] == 15
    assert check["observed"] == pytest.approx(0.15)
    assert check["predicted"] == 0.12
