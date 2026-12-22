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


@pytest.mark.parametrize(
    "changes",
    [
        dict(away_hours=3),
        dict(away_hours=True),
        dict(home_hours=-1),
        dict(home_night=1),
        dict(vacation_drop=1.2),
        dict(away_drop=float("nan")),
        dict(away_drop=-1),
        dict(away_drop=11),
        dict(away_drop=False),
        dict(lead=25),
        dict(smart=True, lead=0),
        dict(smart="on"),
        dict(unknown=0),
    ],
)
def test_bad_mode_preferences(changes):
    with pytest.raises(ValueError):
        presence.validate_modes({**presence.MODE_DEFAULTS, **changes})


def test_override_temperatures_boundaries_and_precedence():
    p = Policy(21, 24, 26, away_drop=1)
    defaults = dict(
        presence.MODE_DEFAULTS,
        away_hours=2,
        home_hours=4,
        home_night=False,
        away_drop=0.5,
        vacation_drop=5,
    )
    series = [replace(s, setback=1.5, away=True) for s in slots(24)]

    def schedule(request):
        plan = presence.configure(request, NOW, TZ, defaults)
        return presence.apply(series, dict(plan=plan, occupied=True), zone_source=True)

    guests = schedule(dict(mode="home", follow=False))
    assert base_for(p, guests[16], "balanced") == 24
    assert guests[17].away and guests[17].setback == 1.5
    assert base_for(p, guests[17], "balanced") == 23
    away = schedule(dict(mode="away", follow=False))
    assert base_for(p, away[8], "balanced") == 23.5
    assert base_for(p, away[9], "balanced") == 23
    assert base_for(p, away[8], "away") == 23
    assert base_for(replace(p, step=1), away[8], "balanced") == 24
    assert base_for(p, replace(away[8], drying=True), "balanced") == 24
    trip = schedule(TRIP)
    assert base_for(p, trip[3], "balanced") == 23
    assert base_for(p, trip[4], "balanced") == 21
    assert base_for(p, trip[12], "balanced") == 22.5
    assert base_for(p, replace(trip[12], away=True), "balanced") == 21
    assert base_for(p, trip[16], "balanced") == 22.5
    defaults.update(vacation_drop=0)
    assert base_for(p, schedule(TRIP)[4], "balanced") == 24
    defaults.update(vacation_drop=None)
    assert base_for(p, schedule(TRIP)[4], "balanced") == 23


async def test_preferences_persist_without_mutating_current_plan():
    from custom_components.heatshift.panel import overview, set_appliances, set_mode_defaults

    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now, prices=[7] * 48)
        entry = await configure(hass)
        shared = house(hass)
        original = presence.MODE_DEFAULTS
        custom = dict(
            original,
            home_night=False,
            away_hours=8,
            away_drop=0.5,
            vacation_drop=3,
            lead=4,
            smart=True,
        )
        request = dict(previous=original, settings=custom)
        with pytest.raises(Unauthorized):
            await call(hass, set_mode_defaults, admin=False, **request)
        assert "error" in await call(hass, set_mode_defaults, previous=original, settings={})
        assert await call(hass, set_mode_defaults, **request) is True
        assert "error" in await call(hass, set_mode_defaults, **request)
        assert shared.presence == presence.automatic()
        assert shared.mode_defaults == custom
        view = await call(hass, overview, days=1)
        assert view["mode_defaults"] == custom
        assert view["zones"][0]["reduction_targets"][6] == 21
        assert view["zones"][0]["reduction_targets"][1] == 23
        action = dict(previous=shared.presence, settings=dict(mode="away", follow=False))
        assert "error" in await call(hass, set_presence, mode_defaults=original, **action)
        assert await call(hass, set_presence, mode_defaults=custom, **action) is True
        snapshot = shared.presence.copy()
        assert snapshot["reduction"] == 0.5 and snapshot["end"] == now + 33 * 900
        assert await call(hass, set_mode_defaults, previous=custom, settings=original) is True
        assert shared.presence == snapshot
        assert await call(hass, set_appliances, items=[], previous=[]) is True
        restored = House(hass)
        await restored.load()
        assert restored.mode_defaults == original and restored.presence == snapshot
        assert await call(hass, set_mode_defaults, **request) is True
        await shared.set_defaults(dict(shared.defaults, spread=4), shared.defaults)
        restored = House(hass)
        await restored.load()
        assert restored.mode_defaults == custom and restored.presence == snapshot
        assert not entry.runtime_data.armed and not writes


async def test_armed_zone_uses_new_drop_only_on_explicit_activation():
    from custom_components.heatshift.panel import set_mode_defaults

    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now, prices=[7] * 48)
        z = (await configure(hass)).runtime_data
        await z.work(z.db.append, synthetic(now), now)
        await z.change(mode="balanced", arm=True, retrain=True)
        assert z.armed
        before = list(writes)
        shared = house(hass)
        saved = dict(shared.mode_defaults, away_drop=1.5)
        assert (
            await call(hass, set_mode_defaults, previous=shared.mode_defaults, settings=saved)
            is True
        )
        assert z.armed and writes == before and z.data["target"] == 23.5
        assert (
            await call(
                hass,
                set_presence,
                previous=shared.presence,
                mode_defaults=saved,
                settings=dict(mode="away", follow=False),
            )
            is True
        )
        assert writes == before
        await z.tick(force=True)
        assert z.data["schedule"][0]["baseline_target"] == 22
        assert z.data["target"] == 22 and z.armed
