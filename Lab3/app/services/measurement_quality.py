"""Physical range check of readings received from nodes."""

from decimal import Decimal
from typing import Any

from app.models.measurement import QUALITY_OUT_OF_RANGE

# Limits of the DHT22 and soil moisture sensors.
PHYSICAL_RANGES: dict[str, tuple[Decimal, Decimal]] = {
    "soil_moisture_pct": (Decimal(0), Decimal(100)),
    "air_temperature_c": (Decimal(-40), Decimal(80)),
    "air_humidity_pct": (Decimal(0), Decimal(100)),
}


def flag_out_of_range(reading: dict[str, Any]) -> dict[str, Any]:
    """Return a copy without impossible values and with the matching quality flag set.

    Other values of the same reading stay usable because one broken sensor
    does not make the remaining sensors wrong.
    """
    checked = dict(reading)
    for field, (low, high) in PHYSICAL_RANGES.items():
        value = checked[field]
        if value is not None and not low <= value <= high:
            checked[field] = None
            checked["quality_flags"] |= QUALITY_OUT_OF_RANGE
    return checked
