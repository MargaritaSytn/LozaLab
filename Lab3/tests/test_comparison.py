"""Comparison of plots (z-scores) and seasonal norms (BL-3)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.db.session import SessionLocal
from app.services.aggregation_service import AggregationService
from app.services.plot_comparison import (
    SeasonalNorm,
    same_week_start,
    seasonal_norm,
    sigma_deviation,
    standardize,
)

HOUR_START = datetime(2026, 5, 3, 3, 0, tzinfo=UTC)


def test_standardize_needs_three_plots():
    assert standardize({"a": 10.0, "b": 20.0}) is None
    result = standardize({"a": 10.0, "b": 20.0, "c": 30.0})
    assert result.mean == 20
    assert result.std == pytest.approx(8.165, abs=0.001)  # population σ = √(200 / 3)
    assert result.z_scores["a"] == pytest.approx(-1.2247, abs=0.0001)
    assert result.z_scores["b"] == 0


def test_standardize_equal_plots_have_zero_deviation():
    assert standardize({"a": 5.0, "b": 5.0, "c": 5.0}).z_scores == {"a": 0, "b": 0, "c": 0}


def test_seasonal_norm_pools_seasons_with_data():
    norm = seasonal_norm({2025: [1.0, 2.0, 3.0], 2024: [], 2023: [5.0]})
    assert (norm.seasons, norm.sample_count, norm.mean) == (2, 4, 2.75)
    assert norm.std == pytest.approx(1.708, abs=0.001)
    assert seasonal_norm({2025: []}) is None


def test_sigma_deviation():
    assert sigma_deviation(19.0, SeasonalNorm(mean=15.0, std=2.0, seasons=1, sample_count=2)) == 2
    assert (
        sigma_deviation(19.0, SeasonalNorm(mean=15.0, std=0.0, seasons=1, sample_count=1)) is None
    )


def test_same_week_of_another_season():
    assert same_week_start(date(2026, 5, 6), 2025) == date(2025, 5, 5)  # ISO week 19
    # 2026 has an ISO week 53, 2025 does not, 2020 does.
    assert same_week_start(date(2026, 12, 31), 2025) is None
    assert same_week_start(date(2026, 12, 31), 2020) == date(2020, 12, 28)


def hour_of_readings(start: datetime, first_seq: int, field: str, value: float) -> list[dict]:
    return [
        {
            "seq_no": first_seq + index,
            "measured_at": (start + timedelta(minutes=15 * index)).isoformat(),
            field: value,
        }
        for index in range(4)
    ]


def aggregate(farm_id: str, start: datetime) -> None:
    with SessionLocal() as db:
        AggregationService(db).aggregate_farm(farm_id, start, start + timedelta(hours=1))


def plots_with_soil_moisture(api, owner, farm_id: str, values: list[float]) -> list[dict]:
    plots = []
    for number, value in enumerate(values, 1):
        plot = api.plot(owner, farm_id, code=f"P-0{number}", name=f"Ділянка {number}")
        node = api.node(owner, farm_id, plot["id"], serial=f"VN-000{number}")
        api.upload(node, hour_of_readings(HOUR_START, 1, "soil_moisture_pct", value))
        plots.append(plot)
    aggregate(farm_id, HOUR_START)
    return plots


def compare(client, owner, farm_id: str) -> dict:
    response = client.get(
        f"/api/v1/farms/{farm_id}/comparisons",
        params={"metric": "soil_moisture", "at": "2026-05-03T03:30:00Z"},
        headers=owner,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_farm_comparison_of_three_plots(api, client, owner, farm):
    plots_with_soil_moisture(api, owner, farm["id"], [20.0, 25.0, 30.0])
    body = compare(client, owner, farm["id"])
    assert body["comparable"] and body["plots_with_data"] == 3
    assert body["mean"] == 25 and body["std"] == 4.08
    assert [plot["z_score"] for plot in body["plots"]] == [-1.22, 0, 1.22]


def test_two_plots_are_not_compared(api, client, owner, farm):
    plots_with_soil_moisture(api, owner, farm["id"], [20.0, 30.0])
    body = compare(client, owner, farm["id"])
    assert not body["comparable"] and body["mean"] is None
    assert all(plot["z_score"] is None for plot in body["plots"])


def test_seasonal_history_against_previous_season(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    last_season = datetime(2025, 5, 6, 10, 0, tzinfo=UTC)  # ISO week 19 of 2025
    this_season = datetime(2026, 5, 6, 10, 0, tzinfo=UTC)  # ISO week 19 of 2026
    field = "air_temperature_c"
    api.upload(
        node,
        hour_of_readings(last_season, 1, field, 14.0)
        + hour_of_readings(last_season + timedelta(hours=1), 5, field, 16.0)
        + hour_of_readings(this_season, 9, field, 19.0),
    )
    for start in (last_season, last_season + timedelta(hours=1), this_season):
        aggregate(farm["id"], start)

    response = client.get(
        f"/api/v1/plots/{plot['id']}/seasons",
        params={"metric": "air_temperature", "date": "2026-05-06"},
        headers=owner,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["iso_week"] == 19 and body["current"]["mean"] == 19
    assert [(week["season"], week["mean"]) for week in body["history"]] == [(2025, 15)]
    assert body["norm_mean"] == 15 and body["norm_std"] == 1.41 and body["norm_seasons"] == 1
    assert body["deviation_sigma"] == 2.83  # (19 − 15) / √2


def test_comparison_of_another_farm_is_hidden(api, client, farm):
    stranger = api.user("stranger@vineyard.ua")
    response = client.get(
        f"/api/v1/farms/{farm['id']}/comparisons",
        params={"metric": "soil_moisture"},
        headers=stranger,
    )
    assert response.status_code == 404
