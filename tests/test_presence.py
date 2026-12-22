"""Household mode and vacation boundary checks, without physical devices."""

from dataclasses import replace
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.heatshift import presence
from custom_components.heatshift.house import House, house
from custom_components.heatshift.panel import set_presence
from custom_components.heatshift.planner import Policy, Slot, base_for

from .lab import lab
from .test_lab import configure, fake_device, sensors, synthetic
from .test_money import call

TZ = ZoneInfo("Europe/Helsinki")
NOW = presence.local_stamp("2026-12-20T08:00", TZ)
TRIP = dict(mode="vacation", follow=True, start="2026-12-20T09:00", end="2026-12-20T12:00", lead=1)


def slots(count=20):
    return [Slot(NOW + i * 900, 12, 0, 8 + i // 4) for i in range(count)]


def test_vacation_and_drying():
    plan = presence.configure(TRIP, NOW, TZ)
    context = dict(plan=plan, occupied=True)
    scheduled = presence.apply(slots(), context)
    assert [s.away for s in scheduled] == [False] * 4 + [True] * 8 + [False] * 8
    assert presence.phase(plan, NOW + 10800) == "return"
    assert presence.current(plan, NOW + 14400) == presence.automatic(True)
    p = Policy(23, 24, 25.5)
    assert base_for(p, scheduled[5], "balanced") == 23
    assert base_for(p, replace(scheduled[5], drying=True), "balanced") == 24
    assert base_for(p, scheduled[13], "balanced") == 24
    assert not any(s.away for s in presence.apply(slots(), dict(context, occupied=False))[12:])


@pytest.mark.parametrize(
    "bad",
    [
        {"lead": 3},
        {"lead": -1},
        {"smart": "true"},
        {"delay": -1},
        {"delay": True},
        {"smart": True, "lead": 0},
        {"end": "2026-12-19T13:00"},
        {"end": "bad"},
        {"start": "2026-12-20T09:10"},
        {"start": "2027-03-28T03:30", "end": "2027-03-29T12:00"},
        {"end": "2027-10-31T03:30"},
        {"follow": "yes"},
        {"mode": "off"},
    ],
)
def test_bad_dates_modes_and_clock_changes(bad):
    with pytest.raises(ValueError):
        presence.configure({**TRIP, **bad}, NOW, TZ)


def test_timed_home_guest_override_and_auto():
    home = presence.configure(dict(mode="home", hours=2, follow=True), NOW + 33, TZ)
    context = dict(plan=home, occupied=False)
    assert [s.away for s in presence.apply(slots(10), context)] == [False] * 9 + [True]
    auto = presence.automatic(True)
    for count, away in ((False, True), (True, False), (None, False)):
        context = dict(plan=auto, occupied=count)
        assert presence.apply(slots(), context)[0].away == away
        assert not presence.apply(slots(), context, zone_source=True)[0].away
    assert not presence.apply(slots(), dict(plan=presence.automatic(), occupied=False))[0].away


async def test_shared_schedule_persists_without_arming_or_writing():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now)
        zone = (await configure(hass, master_on=False)).runtime_data
        old = presence.automatic()
        request = dict(previous=old, settings=dict(mode="away", hours=4, follow=True))
        with pytest.raises(Unauthorized):
            await call(hass, set_presence, admin=False, **request)
        assert house(hass).presence == old
        assert await call(hass, set_presence, **request) is True
        assert "error" in await call(hass, set_presence, **request)
        saved = House(hass)
        await saved.load()
        assert saved.presence["mode"] == "away"
        assert saved.presence["end"] == now + 17 * 900
        assert not zone.armed and not zone.master.enabled and not writes


async def test_household_plan_respects_advisory_and_tracks_occupancy():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now, prices=[7] * 48)
        zone = (await configure(hass)).runtime_data
        await zone.work(zone.db.append, synthetic(now), now)
        await zone.change(mode="balanced", arm=False, retrain=True)
        shared = house(hass)
        hass.states.async_set("zone.home", "0")
        assert (
            await call(
                hass,
                set_presence,
                previous=shared.presence,
                settings=dict(mode="auto", follow=True),
            )
            is True
        )
        await zone.tick()
        assert not zone.data["schedule"][0]["away"]
        assert zone.data["schedule"][3]["away"]
        assert not writes
        assert (
            await call(
                hass,
                set_presence,
                previous=shared.presence,
                settings=dict(mode="auto", follow=True, delay=0),
            )
            is True
        )
        await zone.tick()
        assert zone.data["schedule"][0]["away"]
        assert zone.data["target"] == 22.5
        hass.states.async_set("zone.home", "unknown")
        await zone.tick()
        assert zone.data["target"] == 23.5
        assert not zone.armed and not writes


def smart(speed=0.5, mode="balanced", count=24, **options):
    from custom_components.heatshift.thermal import Model, State

    trip = presence.configure(dict(TRIP, smart=True, lead=2), NOW, TZ)
    context = dict(plan=trip, occupied=True)
    model = Model(
        (0, speed, speed, 0, 0, 0), None, (0.3, 0.6, 0.4, 0), "meter", 800, kw=options.get("kw", 1)
    )
    series = presence.apply(slots(count), context)
    if options.get("peak"):
        series = [replace(s, price=25 if i in (8, 9, 10, 11) else 5) for i, s in enumerate(series)]
    if options.get("dry"):
        series[8] = replace(series[8], drying=True, external=True)
    resumed = dict(trip=trip, at=series[8].ts) if options.get("started") else None
    if resumed:
        series = series[8:]
    return presence.return_plan(
        model,
        State(options.get("initial", 21), None),
        series,
        Policy(18, 21, 24),
        mode,
        21,
        0,
        context,
        resumed,
    )


@pytest.mark.parametrize("profile", ["balanced", "savings", "comfort", "economy"])
def test_smart_return_delays_only_when_worthwhile(profile):
    series, decision, arrival = smart(mode=profile, peak=True)
    full, fixed, original = smart(
        mode=profile, kw=0 if profile != "savings" else 1, peak=True, dry=True
    )
    assert arrival["method"] == "smart", arrival
    assert arrival["start"] > original["start"]
    assert decision.cost < fixed.cost
    assert decision.states[15].probe >= fixed.states[15].probe - 0.15
    assert series[8].away and not series[8].returning
    assert all(x.returning and not x.away for x in series[12:16])
    assert not series[16].returning
    assert full[8].drying and fixed.path[8] == 21


def test_smart_fallbacks_and_latched_return():
    assert smart(count=14)[2]["method"] == "waiting"
    assert smart(kw=0)[2]["method"] == "fixed"
    assert smart(mode="away")[2] is None
    series, d, a = smart(started=True, peak=True)
    assert a["method"] == "started" and series[0].returning and d.target == 21
    assert d.reason == "return heating"
    slow = smart(speed=0.03, peak=True)
    assert slow[2]["start"] < smart(peak=True)[2]["start"]
    assert slow[1].states[15].probe >= 20.85
    assert smart(speed=0.03, initial=20, peak=True)[2]["method"] == "full"


def test_recommendation_history(tmp_path):
    from custom_components.heatshift.storage import Journal

    db = Journal(tmp_path / "history.sqlite")
    db.init({})
    for i, reason in enumerate(["away", "away", "return heating", "return heating", "night"]):
        db.append([], NOW + 900 * i, dict(action=reason, target=21, private_field=42))
    changes = db.recent_changes(NOW + 3600)
    assert [r["at"] for r in changes] == [NOW + 3600, NOW + 1800, NOW]
    assert changes[1]["decision"]["action"] == "return heating"
    assert "private_field" not in changes[1]["decision"]
    assert not db.recent_changes(NOW + 2 * 86400)


async def test_armed_zone_vacation_and_manual_takeover():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now, prices=[7] * 48)
        zone = (await configure(hass)).runtime_data
        await zone.work(zone.db.append, synthetic(now), now)
        shared = house(hass)
        shared.presence = dict(
            mode="vacation", follow=False, start=now - 900, end=now + 4 * 3600, lead=2, smart=True
        )
        await zone.change(mode="balanced", arm=False, retrain=True)
        assert not writes
        await zone.change(arm=True)
        assert writes == [("climate.lab_0", 22.5)]
        assert zone.data["arrival"]["end"] == now + 4 * 3600
        assert zone.data["away"] and not zone.data["schedule"][0]["returning"]
        assert zone.data["schedule"][15]["returning"]
        current = hass.states.get("climate.lab_0")
        hass.states.async_set(
            current.entity_id, "heat", {**current.attributes, "temperature": 24.0}
        )
        await zone.tick(force=True)
        assert not zone.armed and zone.data["status"] == "manual override"
        assert len(writes) == 1


def test_smart_floor_checks_air_even_when_the_probe_recovers():
    from custom_components.heatshift.planner import plan
    from custom_components.heatshift.thermal import Model, State

    context = dict(plan=presence.configure(dict(TRIP, smart=True, lead=2), NOW, TZ), occupied=True)
    priced = [replace(s, price=25 if 8 <= i < 12 else 5) for i, s in enumerate(slots(24))]
    series = presence.apply(priced, context)
    p = Policy(21, 24, 27, kind="floor", air_low=19, air_high=24)
    state = State(24, 21)
    model = Model(
        (0, 0.5, 0.5, 0, 0, 0), (0, 0.08, 0, 0, 0), (0.3, 0.6, 0.4, 0), "meter", 800, kw=1
    )
    baseline = plan(
        model, state, [replace(s, returning=8 <= i < 16) for i, s in enumerate(series)], p
    )
    _, decision, arrival = presence.return_plan(model, state, series, p, "balanced", 24, 0, context)
    assert arrival["start"] < series[12].ts
    assert arrival["air"] == round(decision.states[15].air, 1)
    for i in (15, -1):
        assert decision.states[i].air >= baseline.states[i].air - 0.1
        assert decision.states[i].probe >= baseline.states[i].probe - 0.15
