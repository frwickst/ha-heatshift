"""Time, metering and model tests using synthetic, independent circuits."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift import relay
from custom_components.heatshift.energy import interval
from custom_components.heatshift.observer import aggregate
from custom_components.heatshift.planner import Policy
from custom_components.heatshift.storage import Journal
from custom_components.heatshift.thermal import Sample

from .lab import lab
from .test_lab import configure, fake_device, sensors


def series(start=0):
    return [
        Sample(start + t, 23, 23, 0, demand=0.1, price=-10 if t < 900 else 40)
        for t in range(0, 1800, 300)
    ]


def test_split_at_price_boundary_and_fallback():
    rows = series()
    data = relay.blocks(
        [(0, False), (730.5, True), (915, False), (1300, None)], 0, 1800, rows, 1000, {}, []
    )
    assert set(data) == {600, 900}
    partial = relay.blocks([(0, True)], 0, 520, rows, 1000, {}, [])
    assert set(partial) == {0}
    assert data[600]["runs"] == [[730.5, 900]]
    assert data[900]["seconds"] == 15
    assert data[600]["cost"] == pytest.approx(-169.5 / 36000)
    assert data[900]["cost"] == pytest.approx(15 / 9000)
    p = Policy(21, 23, 25)
    source = ("Pulse estimate", 600, 2)
    assert interval(rows[3], source, p, data)["energy"] == pytest.approx(15 / 3600)
    assert interval(rows[4], source, p, data)["energy"] == pytest.approx(0.01)
    assert interval(rows[3], ("Circuit meter", 0, 1), p, data)["energy"] is None
    assert not relay.blocks([(0, False)], 0, 1800, rows, 1000, {}, [])
    assert not relay.blocks([(0, True)], 0, 1800, rows, 1000, {}, [], stale=200)


def test_matching_requires_two_clean_edges_and_independent_cycles():
    edges = [(0, False), (10, True), (127, False)]
    meter = [(1, 100), (21, 707), (48, 712), (78, 710), (101, 707), (121, 708), (141, 103)]
    assert relay.matches(edges, meter, 600) == [(127, 606)]
    assert not relay.matches(edges, meter[:-1], 600)
    assert not relay.matches(edges, meter[:2] + [(31, 249)] + meter[2:], 600)
    assert not relay.matches(edges[:2] + [(45, None), (49, True)] + edges[2:], meter, 600)
    cycles = [(i * 610, 610 + i % 3) for i in range(8)]
    assert relay.estimate(cycles[:7], 600)["watts"] is None
    assert relay.estimate(cycles + [(5000, 690)], 600)["watts"] == 611
    assert relay.estimate([(i, 610) for i in range(9)], 600)["watts"] is None


def test_reject_weak_synthetic_power_and_outages():
    events = relay.signals(
        [(0, False), (100, True), (180, False), (200, True)],
        [(0, None), (0, 1), (96, 600)],
        [(0, 0), (100.01, 600), (180.2, 0)],
        600,
    )
    assert events == [(0, None), (96, False), (100, True), (180, False), (200, None)]


def test_comparison_requires_supervision_and_price():
    rows = series()
    controls = {r.ts: 23 for r in rows}
    ledger = relay.blocks(
        [(0, True), (60, False)], 0, 1800, rows, 600, controls, [(0, 23), (945, 24), (965, 23)]
    )
    pairs = [(t, dict(static=0.12, timed=0.07)) for t in [0, 900]]
    result = relay.compare(pairs, ledger)
    assert result["minutes"] == 15
    assert result["actual"] == pytest.approx(-0.001)
    assert result["vs_static"] == pytest.approx(0.121)
    ledger[300]["cost"] = None
    assert relay.compare(pairs, ledger) == dict(minutes=0)


def test_replay_and_local_midnight(tmp_path):
    tz = ZoneInfo("Europe/Helsinki")
    start = int(datetime(2026, 1, 1, tzinfo=tz).timestamp()) - 900
    end = start + 1800
    db = Journal(tmp_path / "db")
    db.init(dict(thermostat="a"))
    db.append(series(start), end)
    raw = dict(
        climates=[(start, False), (start + 45, True), (start + 940, False)],
        settings=[(start, 600)],
        powers=[(start, 0), (start + 45.02, 600), (start + 940.07, 0)],
        targets=[(start, 23)],
        phase=[],
        counter=[(start, 10), (end - 120, 10.14)],
    )
    for _ in range(2):
        report, totals = aggregate(
            db,
            end,
            tz,
            dict(fixed_load_demand="w", power="p"),
            600,
            {},
            raw,
            start,
            dict(low=21, base=23, high=24),
            ("Pulse estimate", 600, 2),
        )
        assert report["counter_delta"] == pytest.approx(0.14)
        assert totals["energy_today"] == pytest.approx(40 / 6000)
        for period in report["periods"].values():
            assert period["minutes"] == 15
            assert period["runtime"] == pytest.approx(40 / 60)
        assert len(db.relay_ledger(start, end)) == 6
    db.init(dict(thermostat="b"))
    assert not db.relay_ledger(start, end)


def test_validation_needs_varied_heat_and_improvement():
    from math import sin

    rows = []
    ledger = {}
    temp = 23
    previous = 0
    for i in range(210):
        outside = 7 * sin(i / 20)
        energy = 0.23 if i % 5 in (0, 1) else 0
        for t in range(1800 * i, 1800 * i + 1800, 300):
            rows.append(Sample(t, temp, 23, outside))
            ledger[t] = dict(energy=energy / 6)
        temp += 0.004 * (outside - temp) + 0.7 * energy + 0.3 * previous
        previous = energy
    assert "gain" not in relay.response(ledger, rows[:72], 20)
    fit = relay.response(ledger, rows, 20)
    assert fit["gain"] == pytest.approx(1, abs=0.08)
    assert fit["delayed"] == pytest.approx(30, abs=3)
    assert fit["error"] < fit["unchanged"]
    assert fit["reserve"] > 0
    assert "gain" not in relay.response(ledger, [Sample(s.ts, 23, 23, 0) for s in rows], 20)


async def test_live_events_stop_cleanly_without_actuation():
    async with lab() as hass:
        sensors(hass, int(dt_util.utcnow().timestamp()))
        writes = fake_device(hass)
        entry = await configure(hass, control=False)
        z = entry.runtime_data
        z.cfg["rated_w"] = 600

        def put(action):
            hass.states.async_set(
                z.cfg["thermostat"], "heat", dict(z.climate.attributes, hvac_action=action)
            )

        put("heating")
        await hass.async_block_till_done()
        assert z.observer.readings()["heating_w"] == 600
        assert hass.states.get("sensor.lab_0_heating_relay_power_estimate").state in (
            "600",
            "600.0",
        )
        put("idle")
        await hass.async_block_till_done()
        assert z.observer.live()["watts"] is None
        await z.master.set_enabled(False)
        put("heating")
        await hass.async_block_till_done()
        assert not z.observer.live() and not z.observer.remove
        assert not writes


async def test_real_recorder_and_device_registry():
    from homeassistant.components.recorder import get_instance
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.heatshift.observer import companions

    async with lab(recorder=True) as hass:
        end = int(dt_util.utcnow().timestamp()) // 300 * 300
        sensors(hass, end)
        writes = fake_device(hass)
        entry = await configure(hass, control=False, master_on=False, bootstrap=True)
        zone = entry.runtime_data
        attrs = dict(zone.climate.attributes)
        hass.states.async_remove("climate.lab_0")
        registry = er.async_get(hass)
        dev = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={("lab", "floor")}
        )
        for domain, suffix in (
            ("climate", ""),
            ("sensor", "_power"),
            ("number", "_fixed_load_demand"),
        ):
            key = "lab_0" + suffix
            registry.async_get_or_create(
                domain, "lab", key, suggested_object_id=key, device_id=dev.id
            )
        assert companions(hass, "climate.lab_0") == {
            "power": "sensor.lab_0_power",
            "fixed_load_demand": "number.lab_0_fixed_load_demand",
        }
        units = {"unit_of_measurement": "W"}
        hass.states.async_set(
            "number.lab_0_fixed_load_demand", "600", units, timestamp=float(end - 1900)
        )
        for t, active in [(end - 1890, False), (end - 1710, True), (end - 1250, False)]:
            hass.states.async_set(
                "climate.lab_0",
                "heat",
                dict(attrs, hvac_action="heating" if active else "idle"),
                timestamp=float(t),
            )
            hass.states.async_set(
                "sensor.lab_0_power", "600" if active else "0", units, timestamp=t + 0.01
            )
        await get_instance(hass).async_block_till_done()
        await zone.work(zone.db.append, series(end - 1800), end)
        await zone.master.set_enabled(True)
        await zone.observer.task
        assert zone.observer.report["confirmed"]
        ledger = await zone.work(zone.db.relay_ledger, end - 1800, end)
        assert sum(b["seconds"] for b in ledger.values()) == pytest.approx(460, abs=0.1)
        assert zone.observer.live()["watts"] == 0
        assert not writes
        await zone.master.set_enabled(False)
        assert not zone.observer.report


def test_power_refinement_is_prospective_and_respects_manual_rating(tmp_path):
    start = 1800000000
    end = start + 1800
    for manual in (0, 600):
        db = Journal(tmp_path / f"db-{manual}")
        db.init(dict(thermostat="a"))
        db.append(series(start), end)
        cycles = [(start - 7500 + i * 600, 618) for i in range(10)]
        db.relay_cycles("meter:600", cycles, end)
        raw = dict(
            climates=[(start, True)], settings=[], powers=[], targets=[], phase=[], counter=[]
        )
        report, _ = aggregate(
            db,
            end,
            ZoneInfo("UTC"),
            dict(meter="meter"),
            600,
            {},
            raw,
            start,
            dict(low=21, base=23, high=24, rated_w=manual),
            ("Pulse estimate", 600, 2),
        )
        expected = manual or 618
        assert report["rated"] == expected
        assert report["calibration"]["pairs"] == 10
        ledger = db.relay_ledger(start, end)
        assert ledger[start]["watts"] == 600
        assert ledger[end - 300]["energy"] == pytest.approx(expected / 12000)
        assert ledger[end - 300]["cost"] == pytest.approx(expected / 12000 * 0.4)
