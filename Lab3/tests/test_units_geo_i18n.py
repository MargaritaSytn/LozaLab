"""Unit tests of helper functions that do not need the database."""

import pytest

from app.core.i18n import negotiate_locale, translate
from app.core.units import celsius_to_fahrenheit, hectares_to_acres
from app.services.geo import ring_area_ha, ring_centroid


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, "uk"),
        ("en", "en"),
        ("en-US,en;q=0.9", "en"),
        ("de-DE,en;q=0.5,uk;q=0.8", "uk"),
        ("fr", "uk"),
    ],
)
def test_negotiate_locale(header, expected):
    assert negotiate_locale(header) == expected


def test_translate_substitutes_entity_name():
    assert translate("not_found", "uk", entity="plot") == "Об'єкт «Ділянка» не знайдено"
    assert translate("not_found", "en", entity="plot") == "Plot not found"


def test_unit_conversion():
    assert celsius_to_fahrenheit(0) == 32.0
    assert celsius_to_fahrenheit(-40) == -40.0
    assert hectares_to_acres(1) == 2.47
    assert celsius_to_fahrenheit(None) is None


def test_square_ring_area_and_centroid():
    ring = [[30.0, 46.0], [30.01, 46.0], [30.01, 46.01], [30.0, 46.01], [30.0, 46.0]]
    lat, lon = ring_centroid(ring)
    assert lat == pytest.approx(46.005) and lon == pytest.approx(30.005)
    # 0.01° of longitude at 46° N ≈ 772 m, 0.01° of latitude ≈ 1112 m → ≈ 85.9 ha
    assert ring_area_ha(ring) == pytest.approx(85.9, rel=0.01)
