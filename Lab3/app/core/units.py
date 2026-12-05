"""Conversion between metric and imperial (US customary) units.

Measurements are always stored in metric units (degrees Celsius, percent).
Conversion happens only when data is returned to a user who prefers imperial units.
"""

from decimal import Decimal

from app.models.enums import UnitSystem


def celsius_to_fahrenheit(value: float | Decimal | None) -> float | None:
    """Convert a temperature from °C to °F, keeping ``None`` as is."""
    if value is None:
        return None
    return round(float(value) * 9 / 5 + 32, 2)


def temperature_for(value: float | Decimal | None, unit_system: UnitSystem) -> float | None:
    """Return the temperature in the unit system preferred by the user."""
    if value is None:
        return None
    if unit_system == UnitSystem.IMPERIAL:
        return celsius_to_fahrenheit(value)
    return float(value)


def temperature_unit(unit_system: UnitSystem) -> str:
    """Symbol of the temperature unit for the given unit system."""
    return "°F" if unit_system == UnitSystem.IMPERIAL else "°C"


def hectares_to_acres(value: float | Decimal | None) -> float | None:
    """Convert an area from hectares to acres."""
    if value is None:
        return None
    return round(float(value) * 2.471054, 2)


def temperature_delta_for(value: float | Decimal | None, unit_system: UnitSystem) -> float | None:
    """Convert a temperature difference (e.g. degree days); unlike a reading it has no offset."""
    if value is None:
        return None
    if unit_system == UnitSystem.IMPERIAL:
        return round(float(value) * 9 / 5, 2)
    return float(value)
