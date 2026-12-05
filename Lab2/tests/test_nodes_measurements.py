"""Sensor nodes, device authentication and idempotent measurement ingestion."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import SensorNode

START = datetime(2026, 5, 3, 3, 0, tzinfo=UTC)

CALIBRATION = {
    "soil_adc_dry": 3100,
    "soil_adc_wet": 1250,
    "soil_moisture_dry_pct": 0,
    "soil_moisture_wet_pct": 50,
    "leaf_wet_adc": 2000,
}
THRESHOLDS = {"frost_c": 1, "heat_c": 35, "soil_low_pct": 18}


def readings(first_seq: int, count: int, temperature: float = 12.5) -> list[dict]:
    return [
        {
            "seq_no": first_seq + i,
            "measured_at": (START + timedelta(minutes=15 * (first_seq + i - 1))).isoformat(),
            "soil_moisture_pct": 21.4,
            "air_temperature_c": temperature,
            "air_humidity_pct": 88.0,
            "leaf_is_wet": True,
        }
        for i in range(count)
    ]


@pytest.fixture
def node(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    body = {
        "serial_number": "VN-0001",
        "name": "Вузол 1",
        "plot_id": plot["id"],
        "latitude": 46.13,
        "longitude": 30.38,
    }
    response = client.post(f"/api/v1/farms/{farm['id']}/nodes", json=body, headers=owner)
    assert response.status_code == 201, response.text
    return response.json()


def device(node: dict) -> dict[str, str]:
    return {"X-Device-Key": node["device_key"]}


def test_registration_returns_key_once_and_qr(client, owner, node):
    assert len(node["device_key"]) >= 40
    assert node["qr_payload"] == f"VCMS:NODE:VN-0001:{node['node']['id']}"
    stored = client.get(f"/api/v1/nodes/{node['node']['id']}", headers=owner).json()
    assert "device_key" not in stored and "device_key_hash" not in stored


def test_device_reads_its_configuration(client, node):
    node_id = node["node"]["id"]
    config = client.get(f"/api/v1/nodes/{node_id}/config", headers=device(node))
    assert config.status_code == 200
    assert config.json()["measurement_interval_s"] == 900
    wrong = client.get(f"/api/v1/nodes/{node_id}/config", headers={"X-Device-Key": "x" * 43})
    assert wrong.status_code == 401


def test_batch_is_idempotent(client, owner, node):
    node_id = node["node"]["id"]
    url = f"/api/v1/nodes/{node_id}/measurements:batch"
    first = client.post(
        url,
        json={"firmware_version": "1.0.3", "measurements": readings(1, 3)},
        headers=device(node),
    )
    assert first.status_code == 200, first.text
    assert first.json() == {"accepted": 3, "duplicates": 0, "last_seq_no": 3}

    # The node did not receive the response and sends an overlapping batch again.
    second = client.post(url, json={"measurements": readings(2, 3)}, headers=device(node))
    assert second.json() == {"accepted": 1, "duplicates": 2, "last_seq_no": 4}

    state = client.get(f"/api/v1/nodes/{node_id}", headers=owner).json()
    assert state["last_seq_no"] == 4 and state["firmware_version"] == "1.0.3"
    assert state["last_seen_at"] is not None
    stored = client.get(f"/api/v1/nodes/{node_id}/measurements", headers=owner).json()
    assert [row["seq_no"] for row in stored] == [4, 3, 2, 1]  # newest first
    assert all(row["leaf_is_wet"] is True for row in stored)


def test_measurements_respect_unit_system(api, client, owner, node):
    node_id = node["node"]["id"]
    client.post(
        f"/api/v1/nodes/{node_id}/measurements:batch",
        json={"measurements": readings(1, 1, temperature=25.0)},
        headers=device(node),
    )
    metric = client.get(f"/api/v1/nodes/{node_id}/measurements", headers=owner).json()[0]
    assert metric["air_temperature"] == 25.0 and metric["temperature_unit"] == "°C"

    client.patch("/api/v1/users/me", json={"unit_system": "imperial"}, headers=owner)
    imperial = client.get(f"/api/v1/nodes/{node_id}/measurements", headers=owner).json()[0]
    assert imperial["air_temperature"] == 77.0 and imperial["temperature_unit"] == "°F"


def test_time_filter_uses_utc(client, owner, node):
    node_id = node["node"]["id"]
    client.post(
        f"/api/v1/nodes/{node_id}/measurements:batch",
        json={"measurements": readings(1, 4)},
        headers=device(node),
    )
    # 06:30 in Kyiv (UTC+3 in May) is 03:30 UTC: readings at 03:30 and 03:45 remain.
    response = client.get(
        f"/api/v1/nodes/{node_id}/measurements",
        params={"from": "2026-05-03T06:30:00+03:00"},
        headers=owner,
    )
    assert [row["seq_no"] for row in response.json()] == [4, 3]


def test_user_token_cannot_upload_measurements(api, client, owner, farm, node):
    inspector = api.user("inspector@vineyard.ua")
    api.add_member(owner, farm["id"], "inspector@vineyard.ua", "inspector")
    node_id = node["node"]["id"]
    response = client.post(
        f"/api/v1/nodes/{node_id}/measurements:batch",
        json={"measurements": readings(1, 2)},
        headers=inspector,
    )
    assert response.status_code == 401
    assert client.get(f"/api/v1/nodes/{node_id}/measurements", headers=owner).json() == []


def test_batch_without_credentials_is_rejected(client, node):
    url = f"/api/v1/nodes/{node['node']['id']}/measurements:batch"
    assert client.post(url, json={"measurements": readings(1, 1)}).status_code == 401


@pytest.mark.parametrize(
    ("field", "read_field", "value"),
    [
        ("air_humidity_pct", "air_humidity_pct", 150),
        ("air_temperature_c", "air_temperature", -41),
        ("soil_moisture_pct", "soil_moisture_pct", 1_000_000),
    ],
)
def test_impossible_value_is_flagged_without_losing_the_batch(
    client, owner, node, field, read_field, value
):
    node_id = node["node"]["id"]
    batch = readings(1, 2)
    batch[0][field] = value
    response = client.post(
        f"/api/v1/nodes/{node_id}/measurements:batch",
        json={"measurements": batch},
        headers=device(node),
    )
    assert response.status_code == 200 and response.json()["accepted"] == 2
    good, bad = client.get(f"/api/v1/nodes/{node_id}/measurements", headers=owner).json()
    assert bad[read_field] is None and bad["quality_flags"] == 1
    assert good[read_field] is not None and good["quality_flags"] == 0


def test_boundary_values_are_kept(client, owner, node):
    node_id = node["node"]["id"]
    batch = readings(1, 1, temperature=-40)
    batch[0].update(soil_moisture_pct=0, air_humidity_pct=100)
    client.post(
        f"/api/v1/nodes/{node_id}/measurements:batch",
        json={"measurements": batch},
        headers=device(node),
    )
    row = client.get(f"/api/v1/nodes/{node_id}/measurements", headers=owner).json()[0]
    assert (row["air_temperature"], row["soil_moisture_pct"], row["air_humidity_pct"]) == (
        -40,
        0,
        100,
    )
    assert row["quality_flags"] == 0


def test_config_change_increments_version_and_key_rotation(client, owner, node):
    node_id = node["node"]["id"]
    updated = client.patch(
        f"/api/v1/nodes/{node_id}", json={"measurement_interval_s": 600}, headers=owner
    ).json()
    assert updated["config_version"] == 2
    renamed = client.patch(
        f"/api/v1/nodes/{node_id}", json={"name": "Вузол біля лісосмуги"}, headers=owner
    ).json()
    assert renamed["config_version"] == 2  # renaming does not change the device configuration

    rotated = client.post(f"/api/v1/nodes/{node_id}/rotate-key", headers=owner).json()
    assert client.get(f"/api/v1/nodes/{node_id}/config", headers=device(node)).status_code == 401
    assert client.get(f"/api/v1/nodes/{node_id}/config", headers=device(rotated)).status_code == 200


@pytest.mark.parametrize(("interval_s", "status"), [(9, 422), (10, 200), (3600, 200), (3601, 422)])
def test_interval_limits(client, owner, node, interval_s, status):
    response = client.patch(
        f"/api/v1/nodes/{node['node']['id']}",
        json={"measurement_interval_s": interval_s},
        headers=owner,
    )
    assert response.status_code == status


def test_device_receives_calibration_and_thresholds(client, owner, node):
    node_id = node["node"]["id"]
    body = {"calibration": CALIBRATION, "thresholds": THRESHOLDS}
    assert client.patch(f"/api/v1/nodes/{node_id}", json=body, headers=owner).status_code == 200
    config = client.get(f"/api/v1/nodes/{node_id}/config", headers=device(node)).json()
    assert config["calibration"] == CALIBRATION
    assert config["thresholds"] == THRESHOLDS
    assert config["config_version"] == 2


@pytest.mark.parametrize(
    "body",
    [
        {"calibration": {**CALIBRATION, "soil_adc_wet": CALIBRATION["soil_adc_dry"]}},
        {"calibration": {**CALIBRATION, "soil_moisture_wet_pct": 0}},
        {"thresholds": {**THRESHOLDS, "frost_c": 40}},
    ],
)
def test_contradictory_node_settings_are_rejected(client, owner, node, body):
    response = client.patch(f"/api/v1/nodes/{node['node']['id']}", json=body, headers=owner)
    assert response.status_code == 422


def test_plot_state_shows_latest_reading(api, client, owner, node):
    plot_id = node["node"]["plot_id"]
    url = f"/api/v1/plots/{plot_id}/state"
    (before,) = client.get(url, headers=owner).json()["nodes"]
    assert before["is_online"] is False and before["latest"] is None

    client.post(
        f"/api/v1/nodes/{node['node']['id']}/measurements:batch",
        json={"measurements": readings(1, 3)},
        headers=device(node),
    )
    (after,) = client.get(url, headers=owner).json()["nodes"]
    assert after["is_online"] is True and after["latest"]["seq_no"] == 3

    stranger = api.user("stranger@vineyard.ua")
    assert client.get(url, headers=stranger).status_code == 404


def test_node_is_offline_after_three_missed_intervals():
    now = datetime.now(UTC)
    node = SensorNode(measurement_interval_s=60, last_seen_at=now - timedelta(seconds=150))
    assert node.is_online
    node.last_seen_at = now - timedelta(seconds=181)
    assert not node.is_online


def test_serial_number_is_unique(client, owner, farm, node):
    response = client.post(
        f"/api/v1/farms/{farm['id']}/nodes",
        json={"serial_number": "VN-0001", "name": "Копія"},
        headers=owner,
    )
    assert response.status_code == 409
