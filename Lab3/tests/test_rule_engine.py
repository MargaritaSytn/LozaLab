"""Unit tests of the rule detectors and the severity formula (BL-4)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.services.plot_comparison import SeasonalNorm
from app.services.rule_engine import (
    Detection,
    detect_invalid_readings,
    detect_leaf_wetness,
    detect_plot_deviation,
    detect_seasonal_deviation,
    detect_sharp_change,
    detect_silence,
    detect_stuck_values,
    detect_threshold,
    flagged_runs,
    merge_overlapping,
    threshold_severity,
    z_severity,
)
from app.services.rule_params import (
    LeafWetnessParams,
    PlotDeviationParams,
    SeasonalDeviationParams,
    SharpChangeParams,
    ThresholdParams,
)

T0 = datetime(2026, 7, 1, tzinfo=UTC)
LOW_SOIL = ThresholdParams(threshold=18, op="lt", min_duration_h=6, reference_range=10)


def hours(count: int, start: datetime = T0) -> list[datetime]:
    return [start + timedelta(hours=index) for index in range(count)]


def series(values: list[float | None], start: datetime = T0) -> list[tuple]:
    return list(zip(hours(len(values), start), values, strict=True))


def test_threshold_severity():
    assert threshold_severity(18, 18, 10) == 0.5  # just reached
    assert threshold_severity(14, 18, 10) == pytest.approx(0.7)
    assert threshold_severity(0, 18, 10) == 1.0  # capped
    assert z_severity(2) == 0.5 and z_severity(5) == 1.0


def test_flagged_runs_respect_duration_and_gaps():
    times = hours(3) + hours(3, T0 + timedelta(hours=4))  # hour 3 is missing
    assert flagged_runs(times, [True] * 6, min_hours=3) == [(0, 2), (3, 5)]
    assert flagged_runs(times, [True] * 6, min_hours=4) == []


def test_low_soil_moisture_for_six_hours():
    (detection,) = detect_threshold(series([20, 17, 16, 15, 14, 13, 12, 19]), LOW_SOIL)
    assert detection.start == T0 + timedelta(hours=1)
    assert detection.end == T0 + timedelta(hours=7)
    assert detection.severity == pytest.approx(0.8)  # peak 12 %: 0.5 + 0.5·6/10
    assert detection.causes == [{"peak": 12, "threshold": 18, "duration_h": 6}]


def test_short_or_interrupted_period_does_not_trigger():
    assert detect_threshold(series([17, 17, 17, 17, 17]), LOW_SOIL) == []
    assert detect_threshold(series([17, 17, 17, None, 17, 17, 17]), LOW_SOIL) == []


def test_season_filter_of_frost_rule():
    params = ThresholdParams(threshold=1, op="le", reference_range=5, season=("04-01", "10-31"))
    assert params.in_season(datetime(2026, 4, 1).date())
    assert not params.in_season(datetime(2026, 12, 5).date())


def test_leaf_wetness_at_favourable_weather():
    times = hours(7)
    wet = dict.fromkeys(times, 1.0)
    warm, humid = dict.fromkeys(times, 15.0), dict.fromkeys(times, 95.0)
    (detection,) = detect_leaf_wetness(wet, warm, humid, LeafWetnessParams())
    assert detection.severity == pytest.approx(0.5 + 0.5 / 6)  # 7 h against 6 h, Δ = 6 h
    hot = dict.fromkeys(times, 30.0)
    assert detect_leaf_wetness(wet, hot, humid, LeafWetnessParams()) == []


def test_sharp_soil_moisture_change():
    values = [30, 30, 30, 30, 21, 21]
    (detection,) = detect_sharp_change(series(values), SharpChangeParams(), since=T0)
    assert detection.start == T0 + timedelta(hours=4)
    assert detection.severity == pytest.approx(0.55)  # 9 p.p. against 8 p.p., Δ = 10
    assert detect_sharp_change(series([30, 25, 30]), SharpChangeParams(), since=T0) == []


def test_deviation_from_other_plots():
    params = PlotDeviationParams()
    (detection,) = detect_plot_deviation(series([2.5, -2.6, 3.0, 1.0]), params, "soil_moisture")
    assert detection.severity == 0.75  # |z| = 3 → 3 / 4
    assert detection.causes[0]["z_peak"] == 3.0
    assert detect_plot_deviation(series([2.5, 2.6, 1.0]), params, "soil_moisture") == []


def test_deviation_from_seasonal_norm():
    norm = SeasonalNorm(mean=15, std=2, seasons=1, sample_count=48)
    (detection,) = detect_seasonal_deviation(
        series([16, 20]), lambda _: norm, SeasonalDeviationParams(), "air_temperature"
    )
    assert detection.start == T0 + timedelta(hours=1)
    assert detection.severity == pytest.approx(0.75)  # 2.5 σ: 0.5 + 0.5·(2.5 − 2)
    strict = SeasonalDeviationParams(min_history_seasons=2)
    assert detect_seasonal_deviation(series([20]), lambda _: norm, strict, "t") == []


def test_node_faults():
    frozen = [(hour, 0.0, 4) for hour in hours(6)]
    (stuck,) = detect_stuck_values(frozen, stuck_hours=6, metric="soil_moisture")
    assert stuck.severity == 1 and stuck.causes[0]["fault"] == "stuck"
    single_readings = [(hour, 0.0, 1) for hour in hours(6)]
    assert detect_stuck_values(single_readings, stuck_hours=6, metric="soil_moisture") == []

    now = T0 + timedelta(hours=3)
    assert detect_silence(T0, 900, 3, now).causes[0]["fault"] == "no_data"
    assert detect_silence(now - timedelta(minutes=30), 900, 3, now) is None
    assert detect_invalid_readings([T0 + timedelta(minutes=20)]).end == T0 + timedelta(hours=1)
    assert detect_invalid_readings([]) is None


def test_overlapping_detections_are_merged():
    first = Detection(T0, T0 + timedelta(hours=3), 0.6, [{"a": 1}])
    second = Detection(T0 + timedelta(hours=2), T0 + timedelta(hours=5), 0.9, [{"b": 2}])
    separate = Detection(T0 + timedelta(hours=8), T0 + timedelta(hours=9), 0.5, [{"c": 3}])
    merged, alone = merge_overlapping([second, separate, first])
    assert (merged.start, merged.end, merged.severity) == (T0, T0 + timedelta(hours=5), 0.9)
    assert merged.causes == [{"a": 1}, {"b": 2}] and alone.causes == [{"c": 3}]
