"""Offline checks for the winter simulator. No external market data required."""

import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.heatshift.planner import Slot
from custom_components.heatshift.thermal import State
from tools.winter import Plant, experiment, inputs


@pytest.mark.parametrize("date,minutes,n", [("2025-01-03", 60, 96), ("2026-03-29", 15, 92)])
def test_historical_intervals(tmp_path, date, minutes, n):
    t = datetime.fromisoformat(date).replace(tzinfo=ZoneInfo("Europe/Helsinki")).astimezone(UTC)
    rows = [
        dict(mtu_start=(t + timedelta(minutes=i)).isoformat(), price_eur_mwh=-10)
        for i in range(0, n * 15, minutes)
    ]
    path = tmp_path / (date + ".json")
    path.write_text(json.dumps({"rows": rows}))
    weather = dict(
        time=[(t + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(24)],
        temperature_2m=[-5] * 24,
    )
    (tmp_path / "weather.json").write_text(json.dumps(dict(utc_offset_seconds=0, hourly=weather)))
    slots, timing = inputs(tmp_path, 0.1)
    assert len(slots) == len(timing) == n
    assert all(x.price == pytest.approx(-1.155) for x in slots)
    path.write_text(json.dumps({"rows": rows[1:]}))
    with pytest.raises(ValueError):
        inputs(tmp_path)


def test_separate_delayed_plant_and_no_late_charge():
    plant = Plant(24, 2, 0.25, 0.3, 1.5, 0, 21)
    s = State(24, 21)
    slot = Slot(0, -5, -4, 23, day_average=10)
    warm, _, kwh = plant.advance(s, 25.5, slot, 0.25)
    cold, _, low = plant.advance(s, 23, slot, 0.25)
    assert warm.probe > cold.probe and warm.air == cold.air
    assert 0 <= low < kwh <= 0.5
    for name in ("local", "storage", "flex", "guarded"):
        assert experiment(name, 24, [slot, Slot(900, 40, -2, 0)], s, 0) <= 24
