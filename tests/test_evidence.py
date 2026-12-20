"""Accounting and read-only model regressions. All data are synthetic."""

from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace

import pytest

from custom_components.heatshift.comparison import audit, record, recorded
from custom_components.heatshift.dashboard import load_profile
from custom_components.heatshift.evidence import Calibration, learn, split_day
from custom_components.heatshift.household import decompose, scheduled
from custom_components.heatshift.observer import aggregate
from custom_components.heatshift.recovery import candidate
from custom_components.heatshift.storage import Journal
from custom_components.heatshift.thermal import Sample

from .test_comparison import TZ
from .test_relay import series
from .test_savings import MODEL, START, ZONE, horizon


def measured(tmp_path, offset=0):
    db = Journal(tmp_path / "lab")
    db.init({})
    ledger = {}
    samples = []
    first = int(datetime(2026, 1, 1, 18, 45, tzinfo=TZ).timestamp())
    for i, x in enumerate(horizon([20] * 23)):
        t = first + i * 900
        target = 20 if i == 20 else 21
        control = i >= 20
        info = dict(
            control=control,
            status="controlling" if control else "advisory",
            at=t + 12,
            external="Inactive",
        )
        record(db, t, TZ, MODEL, START, x, 21, dict(target=target), "balanced", execution=info)
        for k in range(t, t + 900, 300):
            energy = (0.13 + offset if not control else 0.05) / 3
            ledger[k] = dict(
                energy=energy,
                cost=energy * 0.2,
                price=20,
                acknowledged=target,
                requested=target,
                supervised=control,
            )
        samples.append(Sample(t + 900, 21, 21, -2))
    stop = first + 23 * 900
    return recorded(db, first, stop), ledger, first, stop, samples


@pytest.mark.parametrize("with_history", [False, True])
def test_control_without_matching_reference_keeps_actual_cost(tmp_path, with_history):
    pairs, ledger, start, stop, samples = measured(tmp_path)
    if with_history:
        # A new weather band has no reference quarters of its own.
        for _, row in pairs[-3:]:
            row["outside"] = -22
    else:
        pairs = pairs[-3:]
        start = pairs[0][0]
    result = audit(pairs, ledger, start, stop, samples)
    assert result["minutes"] == 45
    assert result["actual"] == pytest.approx(0.03)
    assert result["uncertainty"] is None
    assert result["vs_static"] is None
    assert result["evidence"] == "Insufficient evidence"
    assert [r["quarters"] for r in result["reference"]] == ([16] if with_history else [])


def test_priced_matches_and_recovery_across_midnight(tmp_path):
    pairs, ledger, start, stop, samples = measured(tmp_path)
    a = audit(pairs, ledger, start, stop, samples)
    assert a["minutes"] == 45 and a["advisory"] == 300
    assert a["actual"] == pytest.approx(0.03)
    assert a["vs_static"] == pytest.approx(a["static"] - a["actual"])
    assert audit(pairs, ledger, start, stop, [])["vs_static"] is None
    samples[-1] = replace(samples[-1], probe=20)
    assert audit(pairs, ledger, start, stop, samples)["vs_static"] is None


@pytest.mark.parametrize(
    "bad",
    [
        dict(price=None),
        dict(cost=None),
        dict(supervised=False),
        dict(acknowledged=22),
        dict(requested=20),
    ],
)
def test_bad_five_minutes_excludes_quarter(tmp_path, bad):
    pairs, ledger, start, stop, samples = measured(tmp_path)
    ledger[stop - 600].update(bad)
    a = audit(pairs, ledger, start, stop, samples)
    assert a["minutes"] == 30 and a["unverified"] == 15


def test_large_error_old_entries_and_gaps_are_not_savings(tmp_path):
    pairs, ledger, start, stop, samples = measured(tmp_path, 0.1)
    a = audit(pairs, ledger, start, stop, samples)
    assert a["uncertainty"] > abs(a["static"] - a["actual"])
    assert a["vs_static"] is None and a["evidence"] == "Insufficient evidence"
    pairs[-1][1].pop("issued")
    pairs[-2][1]["issued"]["at"] += 80
    a = audit(pairs, ledger, start, stop + 900, samples)
    assert a["unverified"] == 30 and a["missing"] == 15


def test_holdout_has_no_future_training_and_separate_warmth():
    cut = 900 * 200
    end = cut + 86400
    ledger = {}
    raw = {}
    rows = []
    for t in range(0, end + 1, 900):
        hot = t // 900 % 3 == 0
        raw[t] = int(hot)
        rows.append(Sample(t, 21, 21, -2, price=10))
        for stamp in range(t, t + 900, 300):
            ledger[stamp] = dict(seconds=30 if hot else 180, watts=1000, acknowledged=21)
    cal, stats = learn(rows, ledger, raw, set(), cut, end, 21, True)
    assert stats["valid"] and cal.duty[-2] < 0
    assert {g["source"] for g in stats["groups"]} == {"Heating", "Inactive"}
    for t, b in ledger.items():
        if t >= cut:
            b["seconds"] = 290
    other, worse = learn(rows, ledger, raw, set(), cut, end, 21, True)
    assert other.duty == cal.duty and worse["bias"] < 0
    a, b = split_day(int(datetime(2026, 3, 30, tzinfo=TZ).timestamp()), TZ)
    assert b - a == 23 * 3600


def test_recovery_budget_gaps_and_comfort():
    slots = horizon([-30] * 4 + [90] * 8 + [2] * 36)
    best = candidate(MODEL, START, slots, ZONE, error=0.001)
    assert best["target"] > 21 and min(best["targets"]) < 21 and best["targets"][-4:] == [21] * 4
    assert best["net"] == pytest.approx(best["gross"] - best["margin"] - best["reserve"])
    assert "net" not in candidate(MODEL, START, slots, ZONE, error=1)
    assert "net" not in candidate(MODEL, START, slots, replace(ZONE, mild_eur=20), error=0.001)
    assert "net" not in candidate(
        MODEL, START, slots, replace(ZONE, air_low=19, air_high=24), error=0.001
    )
    assert "net" not in candidate(MODEL, START, slots[:6] + slots[7:], ZONE, error=0.001)
    assert "net" not in candidate(
        MODEL, START, [replace(slots[0], drying=True)] + slots[1:], ZONE, error=0.001
    )
    assert "net" not in candidate(
        MODEL, START, slots, ZONE, cal=Calibration((0.2, 0.1, 0.2), {}, {}, False)
    )
    assert "net" not in candidate(MODEL, START, slots, ZONE)


def test_partial_charging_replaces_old_usage_once():
    t = int(datetime(2026, 1, 2, tzinfo=TZ).timestamp())
    start = SimpleNamespace(state="2026-01-02T00:02:30+02:00", attributes={})
    future = scheduled(start, TZ, 6000, 30, t, t + 86400)
    assert future[t] == 3000 and sum(future.values()) == 36000
    readings = {i: 4000 for i in range(t - 86400, t, 300)}
    hist = {i: 3000 for i in readings}
    split = decompose(
        readings,
        [("appliances", hist, {i: future.get(i, 0) for i in range(t, t + 86400, 300)})],
        t,
        TZ,
        t,
        t + 86400,
    )
    view = load_profile(readings, t, TZ, {i: 10 for i in range(t, t + 86400, 900)}, split)
    assert view["hours"][0]["prediction"] == pytest.approx(4)
    assert view["projected"] == pytest.approx(27) and view["projected_cost"] == pytest.approx(2.7)
    assert not decompose(readings, [("appliances", {}, future)], t, TZ, t, t + 86400)


def test_room_runtime_requires_prior_independent_cycle_proof(tmp_path):
    db = Journal(tmp_path / "room")
    db.init({})
    start = 1800000000
    end = start + 1800
    db.append(series(start), end)
    raw = dict(climates=[(start, True)], settings=[], powers=[], targets=[], phase=[], counter=[])
    args = (
        db,
        end,
        TZ,
        dict(meter="phase"),
        600,
        {},
        raw,
        start,
        dict(kind="room", low=21, base=23, high=24, rated_w=600),
        ("Pulse estimate", 600, 2),
    )
    aggregate(*args)
    assert not db.relay_ledger(start, end)
    db.relay_cycles("phase:600", [(start - 7500 + i * 600, 602) for i in range(10)], end)
    aggregate(*args)
    assert list(db.relay_ledger(start, end)) == [end - 300]


async def test_appliance_outlives_plan_without_adding_historical_use_twice(monkeypatch):
    from custom_components.heatshift import dashboard
    from custom_components.heatshift.household import breakdown

    start = int(datetime(2026, 1, 2, tzinfo=TZ).timestamp())
    times = range(start - 86400, start, 300)

    # 1 kW ordinary, 2 kW heating, 3 kW appliance in historical data.
    async def work(*args):
        return {t: {"energy": 2000 / 12000} for t in times}

    async def meter(*args):
        return {t: 3000 for t in times}

    monkeypatch.setattr(dashboard, "snapshot", meter)
    zone = SimpleNamespace(
        closed=False,
        cfg={"load": "sensor.house"},
        armed=True,
        observer=SimpleNamespace(ids={}),
        work=work,
        db=SimpleNamespace(relay_ledger=None),
        data={"status": "controlling", "schedule": [{"at": start, "energy": 0.25}]},
    )
    hass = SimpleNamespace(
        states={"sensor.next": SimpleNamespace(state="2026-01-02T00:00:00+02:00", attributes={})}
    )
    shared = SimpleNamespace(
        appliances=[dict(meter="sensor.device", start="sensor.next", watts=4000, minutes=60)]
    )
    groups, warnings = await breakdown(
        hass,
        shared,
        SimpleNamespace(zones=[zone]),
        "sensor.house",
        {t: 6000 for t in times},
        start,
        TZ,
    )
    assert groups[start] == dict(base=1000, heating=1000, appliances=4000)
    assert groups[start + 900] == dict(base=3000, heating=0, appliances=4000)
    assert sum(groups[start + 3600].values()) == 3000
    assert warnings
