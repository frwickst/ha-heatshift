"""Guided learning exercises real HA Core entries with simulated thermostats."""

from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from homeassistant.util import dt as dt_util

from custom_components.heatshift import learning
from custom_components.heatshift.panel import guided_learning
from custom_components.heatshift.planner import Policy, Slot
from custom_components.heatshift.thermal import Sample, quarters, validate

from .lab import lab
from .test_lab import configure, fake_device, sensors, synthetic
from .test_money import call
from .test_resume import now


def test_progress_tracks_qualified_intervals():
    start = now() - 300 * 900
    rows = [Sample(start + i * 300, 23, 23, 0, 20) for i in range(221 * 3)]

    def report(sequence):
        return learning.coverage(sequence, sequence[-1].ts, True)

    p = report(rows[:1])
    assert p["observations"] == 1 and p["quarters"] == 0 and p["earliest"] == start + 221 * 900
    assert report(rows[: 98 * 3])["examples"] == 96
    assert report(rows[:-3])["windows"] == 47
    assert report(rows)["windows"] == 48
    assert report(rows)["earliest"] == rows[-1].ts
    rows.pop(-7)
    assert report(rows)["windows"] < 48
    assert report(rows)["earliest"] > rows[-1].ts
    assert report(rows)["windows"] == validate(quarters(rows)).count


def test_price_and_limits():
    t = now()
    p = Policy(22, 23, 24, air_low=19, air_high=24)
    obs = Sample(t, 23, 23, 0, 21)
    slots = [Slot(t + i * 900, 5 if i < 4 else 20, 0, 9) for i in range(12)]
    progress = {"quarters": 8, "changes": 0}
    session = {"attempts": 0, "started": t - 3600}

    def offer(s=obs, x=slots):
        return learning.trial(session, progress, s, p, x, t)

    assert offer() == 23.5
    for field in ("guarded", "external", "drying", "away", "setback"):
        assert not offer(x=[replace(slots[0], **{field: True})] + slots[1:])
    assert not offer(x=[replace(slots[0], hour=23)] + slots[1:])
    assert not offer(replace(obs, air=23.8))
    session.update(attempts=1, last=t - 3500, up=True)
    assert not offer(x=slots[::-1])
    session["last"] = t - 21600
    assert not offer()
    assert offer(x=slots[::-1]) == 22.5
    session["attempts"] = 2
    assert not offer(x=slots[::-1])


async def setup(hass, i=0):
    t = now()
    sensors(hass, t, i)
    z = (await configure(hass, i, air=True)).runtime_data
    await z.change(mode="balanced")
    return z


async def begin(z):
    assert await call(z.hass, guided_learning, zone=z.entry.entry_id, enabled=True) is True
    assert z.requested and not z.armed and z.guide
    t = now()
    z.guide["started"] = t - 7200
    history = [Sample(t - i * 300, 23.5, 23.5, 0, 21) for i in range(20, 0, -1)]
    await z.work(z.db.append, history, t)


async def tick(z, t):
    # Simulate the daytime scheduling window in the HA test clock's local timezone.
    from custom_components.heatshift.planner import make_slots

    def daytime(*args):
        return [replace(x, hour=10) for x in make_slots(*args)]

    with patch("custom_components.heatshift.runtime.make_slots", daytime):
        await z.tick(datetime.fromtimestamp(t + 12, timezone.utc))


@pytest.mark.parametrize("end", ["timer", "cancel", "override", "air", "disabled", "weather"])
async def test_trial_recovery(end):
    async with lab() as hass:
        writes = fake_device(hass)
        z = await setup(hass)
        await begin(z)
        t = now()
        await tick(z, t)
        assert writes == [("climate.lab_0", 24)]
        await tick(z, t + 300)
        assert len(writes) == 1 and z.guide["attempts"] == 1 and z.owned
        if end == "timer":
            await tick(z, t + 3600)
            assert z.guide and not z.owned and not z.armed
        if end == "cancel":
            assert await call(hass, guided_learning, zone=z.entry.entry_id, enabled=False)
        if end == "override":
            hass.states.async_set(
                z.climate.entity_id, "heat", dict(z.climate.attributes, temperature=22.5)
            )
            await tick(z, t + 600)
        if end == "air":
            hass.states.async_set("sensor.room_0", "unavailable")
            await tick(z, t + 600)
        if end == "disabled":
            await z.master.set_enabled(False)
        if end == "weather":
            hass.states.async_set("sensor.outside", "unavailable")
            await tick(z, t + 600)
            assert z.resuming and not z.owned and z.guide
            sensors(hass, t)
            await tick(z, t + 900)
            assert not z.resuming and z.guide and z.guide["attempts"] == 1
        if end not in ("timer", "weather"):
            assert not z.requested and not z.master.saved.guides
        if end == "override":
            assert len(writes) == 1 and z.climate.attributes["temperature"] == 22.5
        else:
            assert writes == [("climate.lab_0", 24), ("climate.lab_0", 23.5)]


async def test_only_one_trial_at_a_time():
    async with lab() as hass:
        writes = fake_device(hass)
        a, b = await setup(hass), await setup(hass, 1)
        await begin(a)
        await begin(b)
        for z in [a, b]:
            await tick(z, now())
        assert len(writes) == 1 and a.owned and not b.owned


async def test_restart_and_validation(tmp_path):
    async with lab(config_dir=tmp_path) as hass:
        writes = fake_device(hass)
        z = await setup(hass)
        uid = z.entry.entry_id
        await begin(z)
        assert not writes
    async with lab(config_dir=tmp_path) as hass:
        writes = fake_device(hass)
        z = hass.config_entries.async_get_entry(uid).runtime_data
        sensors(hass, now())
        await z.retry_start(dt_util.utcnow())
        assert not writes and z.guide and not z.armed
        other = await setup(hass, 1)
        for zone in (z, other):
            rows = [replace(s, air=21.0) for s in synthetic(now())]
            await zone.work(zone.db.append, rows, now())
            await zone.change(retrain=True)
            assert zone.validation.ready and zone.validation.room_ready
            assert not zone.guide
        assert z.armed and not other.requested
        assert not z.master.saved.guides
        assert all(entity == "climate.lab_0" for entity, _ in writes)


async def test_no_permission_no_trial():
    async with lab() as hass:
        writes = fake_device(hass)
        sensors(hass, now())
        z = (await configure(hass, air=True, control=False)).runtime_data
        await z.change(mode="balanced")
        assert "error" in await call(hass, guided_learning, zone=z.entry.entry_id, enabled=True)
        assert not writes and not z.requested


def test_relay_requires_validated_response_and_target_movement():
    from types import SimpleNamespace

    rows = []
    ledger = {}
    temp = 23.0
    for j in range(340):
        target = 23.5 if 80 <= j < 84 else 23
        duty = max(
            0, min(1, 0.32 + 0.25 * (target - temp) + ([0.32, 0, -0.32, -0.32, 0, 0.32][j % 6]))
        )
        for i in range(3):
            at = 900 * j + i * 300
            rows.append(Sample(at, temp, target, 0, air=21, demand=duty))
            ledger[at] = dict(energy=duty / 12)
            temp += 0.17 * (duty - 0.32)
    db = SimpleNamespace(relay_ledger=lambda a, b: ledger)

    def train(points, allow):
        return learning.train(db, points, at, Policy(21, 23, 25), allow)[1]

    assert not train(rows, False).ready
    assert train(rows, True).ready
    assert not train([replace(s, target=23) for s in rows], True).ready
    ledger.clear()
    assert not train(rows, True).ready


def test_recovery_is_separate_and_invalidated_on_source_change(tmp_path):
    from custom_components.heatshift.storage import Journal

    db = Journal(tmp_path / "learning")
    t = now()
    db.init({"air": "sensor.previous"})
    db.append([Sample(t, 24, 24, 1, 15)], t)
    db.init({"air": "sensor.current"})
    db.append([Sample(t + 300, 24, 24, 1, 22)], t + 300)
    fresh = [Sample(t, 24, 24, 1, 21), Sample(t + 300, 24, 24, 1, 19), Sample(t - 300, 24, 24, 1)]
    assert db.training_history(t + 300, t, fresh) == fresh[:1]
    assert db.training_history(t + 300, t) == fresh[:1]
    assert [s.air for s in db.samples(t + 300)] == [22]
    db.init({"air": "sensor.third"})
    assert not db.training_history(t + 300, t + 300)
    assert not db.training_history(t + 300, t, fresh)


async def test_recover_current_sensor_only_on_start():
    async with lab(recorder=True) as hass:
        t = now()
        sensors(hass, t)
        writes = fake_device(hass)
        with patch("custom_components.heatshift.runtime.backfill", return_value=[]):
            entry = await configure(hass, air=True, bootstrap=True)
        z = entry.runtime_data
        # Simulate the cutover recorded by an earlier release.
        await z.work(z.db.save, "since", t - 900)
        rows = [replace(s, air=21.0) for s in synthetic(t)]
        with patch("custom_components.heatshift.runtime.backfill", return_value=rows) as restore:
            await hass.config_entries.async_reload(entry.entry_id)
            z = entry.runtime_data
            assert restore.call_args.args[1]["air"] == "sensor.room_0"
            assert z.validation.ready and z.validation.room_ready
            assert z.progress["recovered"] == len(rows) - 2
            assert not writes and not z.requested
            assert all(s.ts > t - 900 for s in await z.work(z.db.samples, t + 900))
            await hass.config_entries.async_reload(entry.entry_id)
            assert restore.call_count == 1
