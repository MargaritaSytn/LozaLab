"""Agrometeorological indicators derived from hourly data (Vision & Scope, BL-2).

The module has no database access, so every formula is checked in unit tests
against reference values.
"""

import math
from collections.abc import Iterable
from datetime import date

# Magnus coefficients for water, valid from -45 to 60 °C.
MAGNUS_B = 17.62
MAGNUS_C_DEG = 243.12

# Tetens equation for the saturation vapour pressure (FAO-56, eq. 11), result in kPa.
TETENS_E0_KPA = 0.6108
TETENS_A = 17.27
TETENS_B_DEG = 237.3

# Grapevine starts growing above 10 °C; heat is accumulated from April 1 (Winkler index).
GDD_BASE_TEMPERATURE_C = 10.0
SEASON_START_MONTH = 4
SEASON_START_DAY = 1

# An hour counts as "wet" when leaves were wet for at least half of the readings.
WET_HOUR_MIN_FRACTION = 0.5

MAX_HUMIDITY_PCT = 100.0


def dew_point_c(temperature_c: float, humidity_pct: float) -> float:
    """Dew point by the Magnus formula: Td = c·γ / (b − γ), γ = ln(RH/100) + b·T/(c + T).

    The logarithm is undefined for zero humidity, so such input is rejected.
    """
    if not 0 < humidity_pct <= MAX_HUMIDITY_PCT:
        raise ValueError(f"Relative humidity must be in (0, 100], got {humidity_pct}")
    gamma = math.log(humidity_pct / MAX_HUMIDITY_PCT) + MAGNUS_B * temperature_c / (
        MAGNUS_C_DEG + temperature_c
    )
    return MAGNUS_C_DEG * gamma / (MAGNUS_B - gamma)


def saturation_vapour_pressure_kpa(temperature_c: float) -> float:
    """Saturation vapour pressure es = 0.6108·exp(17.27·T / (T + 237.3)), kPa."""
    return TETENS_E0_KPA * math.exp(TETENS_A * temperature_c / (temperature_c + TETENS_B_DEG))


def vapour_pressure_deficit_kpa(temperature_c: float, humidity_pct: float) -> float:
    """Vapour pressure deficit VPD = es·(1 − RH/100), kPa: how strongly the air dries leaves."""
    if not 0 <= humidity_pct <= MAX_HUMIDITY_PCT:
        raise ValueError(f"Relative humidity must be in [0, 100], got {humidity_pct}")
    return saturation_vapour_pressure_kpa(temperature_c) * (1 - humidity_pct / MAX_HUMIDITY_PCT)


def degree_days(t_min_c: float, t_max_c: float) -> float:
    """Growing degree days of one day: max(0, (Tmax + Tmin)/2 − 10)."""
    return max(0.0, (t_max_c + t_min_c) / 2 - GDD_BASE_TEMPERATURE_C)


def growing_degree_days(daily_extremes: Iterable[tuple[float, float]]) -> float:
    """Sum of degree days over ``(t_min, t_max)`` pairs; days without data are simply absent."""
    return sum(degree_days(t_min, t_max) for t_min, t_max in daily_extremes)


def leaf_wetness_hours(wet_fractions: Iterable[float]) -> int:
    """Leaf wetness duration (LWD): number of hours whose wet fraction is at least 0.5."""
    return sum(1 for fraction in wet_fractions if fraction >= WET_HOUR_MIN_FRACTION)


def season_start(day: date) -> date:
    """First day of the growing season that contains ``day``."""
    return date(day.year, SEASON_START_MONTH, SEASON_START_DAY)
