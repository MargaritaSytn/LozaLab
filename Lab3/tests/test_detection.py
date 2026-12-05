"""Rules evaluated over stored data: events are created, extended and closed (BL-4)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.db.session import SessionLocal
from app.services.aggregation_service import AggregationService, floor_hour
from app.services.detection_service import DetectionService

# The scenario lies in the past, so the node's real "last seen" time is after it
# and the silence check of R-09 does not interfere.
BASE = floor_hour(datetime.now(UTC)) - timedelta(hours=12)
DRY_HOURS = 8
WET_HOURS = 3


def readings(first_seq: int, start: datetime, count: int, soil: float) -> list[dict]:
    """Quarter-hour readings with a little natural noise, so no sensor looks frozen."""
    return [
        {
            "seq_no": first_seq + index,
            "measured_at": (start + timedelta(minutes=15 * index)).isoformat(),
            "soil_moisture_pct": soil + (index % 2) * 0.4,
            "air_temperature_c": 20 + (index % 3),
            "air_humidity_pct": 60 + (index % 2),
            "leaf_is_wet": False,
        }
        for index in range(count)
    ]


def process(farm_id: str, now: datetime):
    with SessionLocal() as db:
        AggregationService(db).aggregate_farm(farm_id, now - timedelta(hours=48), now)
        return DetectionService(db).evaluate_farm(farm_id, now)


def events(client, owner, farm_id: str) -> list[dict]:
    response = client.get(f"/api/v1/farms/{farm_id}/events", headers=owner)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def dry_plot(api, owner, farm) -> tuple[dict, dict]:
    """A plot whose soil moisture stayed at about 12 % for eight hours."""
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, DRY_HOURS * 4, soil=12.0))
    return plot, node


def test_low_soil_moisture_creates_one_active_event(client, owner, farm, dry_plot):
    now = BASE + timedelta(hours=DRY_HOURS)
    result = process(farm["id"], now)
    assert (result.created, result.closed, result.skipped_rules) == (1, 0, [])

    (event,) = events(client, owner, farm["id"])
    assert event["status"] == "active" and event["ended_at"] is None
    assert event["details"]["rule_code"] == "R-01"
    # Hourly means alternate 12.0 / 12.4 %, so the lowest is 12.2 %: 0.5 + 0.5·(18 − 12.2) / 10
    assert float(event["severity"]) == 0.79
    assert event["ref"] == f"E-{event['id']}"

    repeated = process(farm["id"], now)
    assert (repeated.created, repeated.updated) == (0, 1)
    assert len(events(client, owner, farm["id"])) == 1


def test_event_is_closed_when_soil_is_wet_again(api, client, owner, farm, dry_plot):
    _, node = dry_plot
    process(farm["id"], BASE + timedelta(hours=DRY_HOURS))
    rain = BASE + timedelta(hours=DRY_HOURS)
    api.upload(node, readings(DRY_HOURS * 4 + 1, rain, WET_HOURS * 4, soil=28.0))

    result = process(farm["id"], rain + timedelta(hours=WET_HOURS))
    assert (result.created, result.updated) == (1, 1)
    by_rule = {event["details"]["rule_code"]: event for event in events(client, owner, farm["id"])}
    assert by_rule["R-01"]["status"] == "closed"
    assert datetime.fromisoformat(by_rule["R-01"]["ended_at"]) == rain
    # The jump from 12 to 28 % within 24 h is reported by R-06 as a new event.
    assert by_rule["R-06"]["details"]["causes"][0]["change_pp"] >= 8


def test_plot_rule_overrides_farm_rule(client, owner, farm, dry_plot):
    plot, _ = dry_plot
    rule = {
        "code": "R-01",
        "name_uk": "Низька вологість (молоді лози)",
        "name_en": "Low soil moisture (young vines)",
        "metric": "soil_moisture",
        "weight": 40,
        "plot_id": plot["id"],
        "params": {"threshold": 10, "op": "lt", "min_duration_h": 6, "reference_range": 10},
    }
    response = client.post(f"/api/v1/farms/{farm['id']}/rules", json=rule, headers=owner)
    assert response.status_code == 201, response.text

    assert process(farm["id"], BASE + timedelta(hours=DRY_HOURS)).created == 0


def test_rule_with_broken_parameters_is_skipped(client, owner, farm, dry_plot):
    rules = client.get(f"/api/v1/farms/{farm['id']}/rules", headers=owner).json()
    low_soil = next(rule for rule in rules if rule["code"] == "R-01")
    client.patch(f"/api/v1/rules/{low_soil['id']}", json={"params": {"op": "below"}}, headers=owner)
    result = process(farm["id"], BASE + timedelta(hours=DRY_HOURS))
    assert result.skipped_rules == ["R-01"] and result.created == 0


def test_impossible_values_create_node_fault_event(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    broken = readings(1, BASE, 4, soil=24.0)
    broken[1]["soil_moisture_pct"] = 150  # beyond the physical range
    api.upload(node, broken)

    result = process(farm["id"], BASE + timedelta(hours=2))
    assert result.created == 1
    (event,) = events(client, owner, farm["id"])
    assert event["details"]["rule_code"] == "R-09"
    assert event["node_id"] == node["node"]["id"] and float(event["severity"]) == 1
    assert event["details"]["causes"][0]["fault"] == "invalid_values"


def steady_hours(first_seq: int, start: datetime, values: list[float], **fields) -> list[dict]:
    """Four readings per hour; ``values`` gives the air temperature of every hour."""
    return [
        {
            "seq_no": first_seq + hour * 4 + quarter,
            "measured_at": (start + timedelta(hours=hour, minutes=15 * quarter)).isoformat(),
            "soil_moisture_pct": 25.0 + quarter * 0.2,
            "air_temperature_c": value,
            "air_humidity_pct": 60.0 + quarter,
            **fields,
        }
        for hour, value in enumerate(values)
        for quarter in range(4)
    ]


def test_long_leaf_wetness_creates_event(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    humid_night = steady_hours(1, BASE, [15.0] * 7, leaf_is_wet=True)
    for index, reading in enumerate(humid_night):
        # Small changes between readings: perfectly constant values would mean a frozen sensor.
        reading["air_temperature_c"] += index % 2 * 0.3
        reading["air_humidity_pct"] = 95.0 + index % 2
    api.upload(node, humid_night)

    process(farm["id"], BASE + timedelta(hours=7))
    (event,) = events(client, owner, farm["id"])
    assert event["details"]["rule_code"] == "R-05"
    assert event["details"]["causes"] == [{"wet_hours": 7, "threshold": 6}]


def test_plot_deviating_from_five_others(api, client, owner, farm):
    # With the population σ one outlier among n plots has |z| = √(n − 1),
    # so |z| ≥ 2 is reachable only from five plots on; six give |z| = √5.
    for number, soil in enumerate([25.0] * 5 + [15.0], 1):
        plot = api.plot(owner, farm["id"], code=f"P-0{number}", name=f"Ділянка {number}")
        node = api.node(owner, farm["id"], plot["id"], serial=f"VN-000{number}")
        api.upload(node, readings(1, BASE, 4 * 4, soil=soil))

    process(farm["id"], BASE + timedelta(hours=4))
    (event,) = events(client, owner, farm["id"])
    assert event["details"]["rule_code"] == "R-07"
    assert event["details"]["causes"][0]["z_peak"] == -2.24
    assert float(event["severity"]) == 0.56  # √5 / 4


def test_deviation_from_last_season(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    last_season = BASE - timedelta(weeks=52)  # the same weekday of the same ISO week
    api.upload(node, steady_hours(1, last_season, [14.0, 16.0] * 3))
    api.upload(node, steady_hours(100, BASE, [20.0, 20.0, 20.0]))
    with SessionLocal() as db:
        AggregationService(db).aggregate_farm(
            farm["id"], last_season, last_season + timedelta(hours=6)
        )

    process(farm["id"], BASE + timedelta(hours=3))
    (event,) = events(client, owner, farm["id"])
    assert event["details"]["rule_code"] == "R-08"
    # Norm: mean 15 °C, σ = 1.1 °C; 20 °C is 4.56 σ away, so the severity is capped at 1.
    assert event["details"]["causes"][0]["sigma_peak"] == 4.56
    assert float(event["severity"]) == 1
