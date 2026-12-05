"""Hourly aggregation of readings and daily indicators of a plot (BL-1, BL-2)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import HourlyAggregate
from app.models.measurement import QUALITY_SENSOR_ERROR
from app.services.aggregation_service import AggregationService

START = datetime(2026, 5, 3, 3, 0, tzinfo=UTC)
PERIOD = {"from": "2026-05-03T00:00:00Z", "to": "2026-05-03T06:00:00Z"}

# Hour 03:00: the third reading is from a broken sensor and must be ignored.
# Hour 04:00: four good readings. Hour 05:00: the node was silent.
TEMPERATURES = [10.0, 12.0, 99.0, 14.0, 16.0, 18.0, 20.0, 22.0]
BROKEN_INDEX = 2


def readings() -> list[dict]:
    return [
        {
            "seq_no": index + 1,
            "measured_at": (START + timedelta(minutes=15 * index)).isoformat(),
            "soil_moisture_pct": 21.0,
            "air_temperature_c": temperature,
            "air_humidity_pct": 88.0,
            "leaf_is_wet": True,
            "quality_flags": QUALITY_SENSOR_ERROR if index == BROKEN_INDEX else 0,
        }
        for index, temperature in enumerate(TEMPERATURES)
    ]


@pytest.fixture
def plot(api, owner, farm) -> dict:
    plot = api.plot(owner, farm["id"])
    api.upload(api.node(owner, farm["id"], plot["id"]), readings())
    return plot


def aggregate(farm_id: str) -> int:
    with SessionLocal() as db:
        return AggregationService(db).aggregate_farm(farm_id, START, START + timedelta(hours=3))


def stored_rows() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(HourlyAggregate))


def test_aggregation_writes_every_hour_and_metric_once(farm, plot):
    assert aggregate(farm["id"]) == 3 * 4  # 3 hours × 4 metrics
    assert aggregate(farm["id"]) == 12
    assert stored_rows() == 12  # the second run overwrote rows instead of adding new ones


def test_hourly_series_skips_broken_readings_and_keeps_gaps(client, owner, farm, plot):
    aggregate(farm["id"])
    response = client.get(
        f"/api/v1/plots/{plot['id']}/aggregates",
        params={"metric": "air_temperature", **PERIOD},
        headers=owner,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["unit"] == "°C"
    first, second, silent = body["points"]
    assert (first["sample_count"], first["minimum"], first["maximum"]) == (3, 10, 14)
    assert first["mean"] == 12 and first["completeness"] == 0.75
    assert (second["sample_count"], second["mean"], second["completeness"]) == (4, 19, 1)
    assert silent["sample_count"] == 0 and silent["mean"] is None and silent["completeness"] == 0


def test_hourly_series_in_imperial_units(client, owner, farm, plot):
    aggregate(farm["id"])
    client.patch("/api/v1/users/me", json={"unit_system": "imperial"}, headers=owner)
    body = client.get(
        f"/api/v1/plots/{plot['id']}/aggregates",
        params={"metric": "air_temperature", **PERIOD},
        headers=owner,
    ).json()
    assert body["unit"] == "°F" and body["points"][1]["mean"] == 66.2  # 19 °C


def test_daily_indicators(client, owner, farm, plot):
    aggregate(farm["id"])
    response = client.get(
        f"/api/v1/plots/{plot['id']}/indicators", params={"date": "2026-05-03"}, headers=owner
    )
    assert response.status_code == 200, response.text
    day = response.json()
    assert day["timezone"] == "Europe/Kyiv" and day["season_start"] == "2026-04-01"
    assert (day["air_temperature_min"], day["air_temperature_max"]) == (10, 22)
    assert day["air_temperature_mean"] == 15.5 and day["hours_with_data"] == 2
    assert day["leaf_wetness_hours"] == 2
    assert day["gdd_day"] == 6 and day["gdd_season"] == 6  # (10 + 22) / 2 − 10
    # Mean of the hourly dew points at 12 °C and 19 °C with RH = 88 %.
    assert day["dew_point_mean"] == pytest.approx(13.5, abs=0.1)
    assert 0 < day["vpd_mean_kpa"] < day["vpd_max_kpa"]


def test_analytics_of_another_farm_is_hidden(api, client, plot):
    stranger = api.user("stranger@vineyard.ua")
    response = client.get(
        f"/api/v1/plots/{plot['id']}/indicators", params={"date": "2026-05-03"}, headers=stranger
    )
    assert response.status_code == 404


def test_too_long_period_is_rejected_with_localized_message(client, owner, plot):
    response = client.get(
        f"/api/v1/plots/{plot['id']}/aggregates",
        params={"metric": "soil_moisture", "from": "2026-01-01T00:00:00Z", "to": PERIOD["to"]},
        headers={**owner, "Accept-Language": "en"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "period_invalid"
    assert "31 days" in response.json()["error"]["message"]
