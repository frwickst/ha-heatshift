"""Accounting tests with no real household inputs."""

import pytest

from tools.winter_costs import Day, attribute, compare


def test_separate_daily_timing_and_difference_in_heating():
    result = attribute([Day(1, 0.10, 2, 0.15), Day(3, 0.90, 1, 0.30)])
    assert result.saving_eur == pytest.approx(0.55)
    assert result.volume_eur == pytest.approx(0.25)
    assert result.between_days_eur == pytest.approx(0.25)
    assert result.within_day_eur == pytest.approx(0.05)
    assert result.unmatched_eur == 0


def test_negative_prices_and_days_without_reference_heat():
    # Buying twice as much at a negative flat rate produces no timing benefit.
    result = attribute([Day(1, -0.02, 2, -0.04)])
    assert result.volume_eur == pytest.approx(0.02)
    assert result.within_day_eur == result.between_days_eur == 0
    assert attribute([Day(0, 0, 1, -0.03)]).unmatched_eur == pytest.approx(0.03)
    result = attribute([Day(1, 0.1, 0, 0), Day(0, 0, 1, 0.06)])
    assert result.volume_eur == 0
    assert result.unmatched_eur == pytest.approx(0.04)


@pytest.mark.parametrize(
    "data", [[], [Day(-1, 0.1, 1, 1)], [Day(0, 0.1, 0, 0)], [Day(float("nan"), 1, 1, 1)]]
)
def test_bad_days(data):
    with pytest.raises(ValueError):
        attribute(data)


def test_compare_files(tmp_path):
    header = "at,day,kwh,price,eur\n"
    ref = "0,day1,1,2,0.02\n900,day1,2,4,0.08\n"
    alt = "0,day1,2,2,0.04\n900,day1,1,4,0.04\n"
    for zone in (0, 1):
        for label in ("timed", "static", "integration", "preview"):
            rows = alt if label == "preview" else ref
            (tmp_path / f"{zone}-{label}.csv").write_text(header + rows)
    result = compare(tmp_path, "preview")
    assert result["totals"]["preview"]["within_day_eur"] == pytest.approx(0.04)
    assert result["totals"]["preview"]["volume_eur"] == 0
    for mistake in (
        alt.replace("900,", "1800,"),
        alt.replace(",4,", ",5,"),
        alt.replace(".04", ".08"),
        alt.splitlines()[0],
    ):
        (tmp_path / "1-preview.csv").write_text(header + mistake)
        with pytest.raises(ValueError):
            compare(tmp_path, "preview")
