"""Unit tests of the formulas of BL-1 and BL-2 against hand-calculated values."""

from datetime import date

import pytest

from app.services.agro_metrics import (
    degree_days,
    dew_point_c,
    growing_degree_days,
    leaf_wetness_hours,
    saturation_vapour_pressure_kpa,
    season_start,
    vapour_pressure_deficit_kpa,
)
from app.services.descriptive_stats import describe


def test_dew_point_by_magnus_formula():
    # γ = ln(0.5) + 17.62·20 / 263.12 = 0.64617; Td = 243.12·γ / (17.62 − γ) = 9.26 °C
    assert dew_point_c(20, 50) == pytest.approx(9.26, abs=0.01)


def test_dew_point_equals_temperature_in_saturated_air():
    assert dew_point_c(14.3, 100) == pytest.approx(14.3)


@pytest.mark.parametrize("humidity", [0, -5, 101])
def test_dew_point_rejects_impossible_humidity(humidity):
    with pytest.raises(ValueError):
        dew_point_c(20, humidity)


def test_vapour_pressure_deficit():
    assert saturation_vapour_pressure_kpa(0) == pytest.approx(0.6108)
    # es(25 °C) = 0.6108·exp(17.27·25 / 262.3) = 3.168 kPa; VPD = 3.168·(1 − 0.6) = 1.267 kPa
    assert vapour_pressure_deficit_kpa(25, 60) == pytest.approx(1.267, abs=0.001)
    assert vapour_pressure_deficit_kpa(25, 100) == 0


def test_growing_degree_days():
    assert degree_days(12, 24) == 8
    assert degree_days(2, 8) == 0  # a cold day never decreases the sum
    assert growing_degree_days([(12, 24), (2, 8), (15, 25)]) == 18
    assert season_start(date(2026, 7, 15)) == date(2026, 4, 1)


def test_leaf_wetness_duration_counts_half_wet_hours():
    assert leaf_wetness_hours([0.5, 0.49, 1.0, 0.0, 0.75]) == 3


def test_describe_hour_of_readings():
    stats = describe([1, 2, 3, 4], expected_count=4)
    assert (stats.count, stats.minimum, stats.maximum) == (4, 1, 4)
    assert stats.mean == 2.5 and stats.median == 2.5
    assert stats.std == pytest.approx(1.291, abs=0.001)  # sample standard deviation
    assert stats.completeness == 1


def test_describe_partial_and_empty_hours():
    single = describe([5.0], expected_count=4)
    assert single.std == 0 and single.completeness == 0.25
    empty = describe([], expected_count=4)
    assert empty.count == 0 and empty.mean is None and empty.completeness == 0
    # Extra readings sent out of schedule do not make an hour "more than complete".
    assert describe([1.0] * 6, expected_count=4).completeness == 1
