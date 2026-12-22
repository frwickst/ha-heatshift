"""Calendar reporting. These numbers must not be used by the controller."""

from datetime import date
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.heatshift import accounting as money
from custom_components.heatshift.panel import overview, savings_history
from custom_components.heatshift.storage import Journal

from .lab import lab
from .test_evidence import measured
from .test_lab import configure, fake_device, sensors
from .test_money import call

TZ = ZoneInfo("Europe/Helsinki")


def test_same_targets_zero_even_with_relay_error_and_advisory_noise(tmp_path):
    pairs, ledger, start, end, _ = measured(tmp_path)
    for t, r in pairs:
        r.update(static=100, plan=20)  # legacy stored trajectories can include advisory
        r["target"] = r["base"]
        for i in range(3):
            ledger[t + 300 * i].update(requested=r["base"], acknowledged=r["base"])
    got = money.completed(pairs, ledger, start, end)
    assert got["minutes"] == 45
    assert got["difference"] == 0
    assert got["relay"] == pytest.approx(0.03)
    assert got["relay"] != got["plan"]
    assert got["through"] == end
    missing = money.completed(pairs[:-3], ledger, start, end)
    assert missing["difference"] is None and not missing["rooms"]
    assert money.combine([got, missing])["difference"] == 0
    assert money.combine([missing, missing])["difference"] is None


def test_replays_two_trajectories_and_resets_after_gap(tmp_path):
    pairs, ledger, start, end, _ = measured(tmp_path)
    # First controlled quarter has a lower target. Following quarters pay back part of it.
    one = money.completed(pairs, ledger, start, end - 1800)
    full = money.completed(pairs, ledger, start, end)
    assert 0 < full["difference"] < one["difference"]
    assert full["minutes"] == 45 and full["through"] == end
    assert money.completed(pairs, ledger, start, end - 1)["minutes"] == 30
    ledger.pop(end - 1500)
    broken = money.completed(pairs, ledger, start, end)
    assert broken["difference"] == pytest.approx(one["difference"])
    assert broken["minutes"] == 30
    assert money.combine([full, broken])["rooms"] == 2


@pytest.mark.parametrize(
    "reason",
    [
        "coast",
        "late",
        "old",
        "no price",
        "partial",
        "advisory",
        "changed",
        "supervision",
        "tariff",
        "missing",
        "no kW",
    ],
)
def test_missing_is_not_zero(tmp_path, reason):
    pairs, ledger, start, end, _ = measured(tmp_path)
    t, r = pairs[-3]
    b = ledger[t + 600]
    if reason == "late":
        r["issued"]["at"] = t + 26
    if reason == "old":
        r.pop("issued")
    if reason == "coast":
        r["issued"]["phase"] = "Coast"
    if reason == "advisory":
        r["issued"]["status"] = "advisory"
    if reason == "no price":
        b["cost"] = None
    if reason == "supervision":
        b["supervised"] = False
    if reason == "tariff":
        b["price"] = 30
    if reason == "changed":
        b["acknowledged"] = 21
    if reason == "missing":
        ledger.pop(t + 300)
    if reason == "partial":
        end = t + 899
    if reason == "no kW":
        r["model"]["kw"] = 0
    got = money.completed([(t, r)], ledger, start, end)
    assert got["difference"] is got["plan"] is got["relay"] is None
    assert not got["minutes"]


def test_signed_tariff(tmp_path):
    pairs, ledger, start, end, _ = measured(tmp_path)
    for _, r in pairs:
        r["price"] = -5
    for b in ledger.values():
        b["price"] = -5
        b["cost"] = -b["energy"] * 0.05
    report = money.completed(pairs, ledger, start, end)
    assert report["usual"] < 0 and report["difference"] < 0 and report["relay"] < 0


def test_date_ranges_and_page_consistency(tmp_path):
    pairs, ledger, start, end, _ = measured(tmp_path)
    db = Journal(tmp_path / "lab")
    db.save_relay(ledger)
    small = money.page(db, money.dates(end, TZ, 7))
    large = money.page(db, money.dates(end, TZ, 30))
    assert large[-7:] == small
    assert small[-2]["minutes"] == 15 and small[-2]["difference"] > 0
    assert small[-1]["minutes"] == 30 and small[-1]["difference"] == 0
    assert small[-3]["minutes"] == 0 and small[-3]["difference"] is None
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO record VALUES('since',?)", (str(pairs[-3][0]),))
    assert money.page(db, money.dates(end, TZ, 7))[-2]["difference"] is None


@pytest.mark.parametrize(
    ("day", "hours"), [("2026-03-29", 23), ("2026-10-25", 25), ("2026-12-22", 24)]
)
def test_calendar_forecast_dst_and_no_double_count(day, hours):
    midnight = money.midnight(date.fromisoformat(day), TZ)
    now = midnight - 9 * 60
    start = midnight - 900
    rows = [dict(at=start + i * 900, static_cost=0.04, cost=0.03, price=10) for i in range(120)]
    data = dict(status="controlling", schedule=rows)
    later, tomorrow = money.upcoming(now, TZ, data, True)
    assert later["minutes"] == 15 and later["through"] == midnight
    assert later["difference"] == pytest.approx(0.01)
    assert tomorrow["minutes"] == tomorrow["expected"] == hours * 60
    assert tomorrow["difference"] == pytest.approx(0.01 * hours * 4)
    assert tomorrow["through"] == midnight + hours * 3600
    periods = money.dates(tomorrow["through"], TZ, 7)
    assert periods[-2] == (day, midnight, tomorrow["through"])
    assert periods[-1][1] == periods[-1][2]
    assert money.upcoming(now, TZ, data, False)[0]["difference"] is None
    assert money.upcoming(now, TZ, {**data, "status": "advisory"}, True)[1]["difference"] is None
    assert money.upcoming(now + 900, TZ, data, True)[0]["difference"] is None
    for key in ("at", "price", "cost", "static_cost"):
        damaged = [dict(r) for r in rows]
        damaged[3][key] = None if key != "at" else damaged[2][key]
        end = money.upcoming(now, TZ, {**data, "schedule": damaged}, True)[1]
        assert end["minutes"] == 30 and end["expected"] > end["minutes"]


async def test_date_paging_and_permissions():
    async with lab() as hass:
        now = int(dt_util.utcnow().timestamp()) // 900 * 900
        writes = fake_device(hass)
        sensors(hass, now)
        zone = await configure(hass, master_on=False)
        with pytest.raises(Unauthorized):
            await call(hass, savings_history, admin=False, days=7)
        a = await call(hass, savings_history, days=30)
        b = await call(hass, savings_history, days=30, until=a["earlier"], zone=zone.entry_id)
        assert not a["later"] and b["later"] == a["today"]
        assert len({d["date"] for d in a["days"] + b["days"]}) == 60
        assert all(d["difference"] is None for d in a["days"])
        assert "error" in await call(hass, savings_history, days=7, until="2000-01-01")
        assert "error" in await call(hass, savings_history, days=7, zone="not-installed")
        result = await call(hass, overview, days=1)
        assert result["savings"]["today"]["difference"] is None
        assert result["zones"][0]["savings"]["remaining"]["difference"] is None
        assert not writes


async def test_whole_home_matches_the_same_day_in_each_room_and_after_reload(tmp_path):
    """Use actual HA config entries, SQL ledgers and panel handlers, even with master off."""
    import json
    from datetime import datetime
    from unittest.mock import patch

    pairs, ledger, _, stop, _ = measured(tmp_path)
    clock = datetime(2026, 12, 21, 12, 35, tzinfo=TZ)
    end = int(clock.timestamp()) // 900 * 900
    offset = end - stop

    def seed(db, count):
        with db.connect() as conn:
            for t, r in pairs[-count:]:
                shifted = dict(r, issued={**r["issued"], "at": t + offset + 12})
                conn.execute(
                    "INSERT INTO comparisons VALUES (?,?)", (t + offset, json.dumps(shifted))
                )
        db.save_relay(
            {
                k + offset: dict(v, seconds=100, runs=[[0, 100]])
                for k, v in ledger.items()
                if k >= stop - count * 900
            }
        )

    async with lab() as hass:
        writes = fake_device(hass)
        rooms = []
        for i in range(3):
            sensors(hass, end, i=i)
            entry = await configure(hass, i=i, master_on=False)
            rooms.append(entry.entry_id)
            if i:
                await hass.async_add_executor_job(seed, entry.runtime_data.db, i + 1)
        with patch("custom_components.heatshift.panel.dt_util.utcnow", return_value=clock):
            home = await call(hass, overview, days=1)
            total = home["savings"]["today"]
            assert total["minutes"] == 75
            assert total["expected"] == 2 * 750
            assert total["rooms"] == 2
            assert total["relay"] == pytest.approx(0.05)
            assert total["difference"] != 0
            assert home["savings"]["remaining"]["difference"] is None
            assert home["zones"][0]["savings"]["today"]["difference"] is None
            assert (await call(hass, savings_history, days=7))["days"][-1] == dict(
                date="2026-12-21", **total
            )
            for room in home["zones"]:
                day = (await call(hass, savings_history, zone=room["id"], days=30))["days"][-1]
                assert day == dict(date="2026-12-21", **room["savings"]["today"])
            assert await hass.config_entries.async_reload(rooms[-1])
            await hass.async_block_till_done()
            reloaded = await call(hass, overview, days=1)
            assert reloaded["savings"] == home["savings"]
            assert not writes
