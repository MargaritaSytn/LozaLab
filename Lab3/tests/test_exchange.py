"""Export and import of farm data (IR-17); export and erasure of personal data (MF-21)."""

import csv
import io
from datetime import timedelta

import pytest

from tests.conftest import PASSWORD
from tests.scenarios import BASE, readings
from tests.test_admin import audit
from tests.test_farms_plots import SQUARE_100M
from tests.test_tasks_inspections import create_task, inspection_body


@pytest.fixture
def plot(client, owner, farm) -> dict:
    body = {"code": "SH-01", "name": "Шабо Північ", "contour": SQUARE_100M}
    response = client.post(f"/api/v1/farms/{farm['id']}/plots", json=body, headers=owner)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def dry_rule(client, owner, farm, plot) -> dict:
    """A plot-specific copy of R-01 with a stricter threshold."""
    body = {
        "code": "R-01",
        "name_uk": "Суха ділянка",
        "name_en": "Dry plot",
        "metric": "soil_moisture",
        "weight": 45,
        "params": {"threshold": 22, "op": "lt", "min_duration_h": 4, "reference_range": 10},
        "plot_id": plot["id"],
    }
    response = client.post(f"/api/v1/farms/{farm['id']}/rules", json=body, headers=owner)
    assert response.status_code == 201, response.text
    return response.json()


def export(client, headers: dict, farm_id: str) -> dict:
    response = client.get(f"/api/v1/farms/{farm_id}/export", headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-disposition"].startswith("attachment")
    return response.json()


def test_farm_export(api, client, owner, farm, plot, dry_rule):
    node = api.node(owner, farm["id"], plot["id"])
    document = export(client, owner, farm["id"])
    assert document["format"] == 1 and document["farm"]["name"] == farm["name"]
    (exported_plot,) = document["plots"]
    assert exported_plot["code"] == "SH-01" and exported_plot["contour"]["type"] == "Polygon"
    override = [rule for rule in document["rules"] if rule["plot_code"] == "SH-01"]
    assert [rule["params"]["threshold"] for rule in override] == [22]
    assert len(document["rules"]) == 10  # nine farm rules and the override
    assert document["nodes"][0]["serial_number"] == node["node"]["serial_number"]
    assert node["device_key"] not in str(document)


def test_import_into_another_farm_and_repeat(api, client, owner, farm, plot, dry_rule):
    document = export(client, owner, farm["id"])
    other = api.farm(owner, name="Нове господарство")
    url = f"/api/v1/farms/{other['id']}/import"

    first = client.post(url, json=document, headers=owner)
    assert first.status_code == 200, first.text
    assert first.json() == {
        "plots_created": 1,
        "plots_updated": 0,
        "rules_created": 1,
        "rules_updated": 9,
    }
    # Importing the same document again changes nothing new.
    again = client.post(url, json=document, headers=owner).json()
    assert (again["plots_created"], again["rules_created"]) == (0, 0)

    plots = client.get(f"/api/v1/farms/{other['id']}/plots", headers=owner).json()
    assert plots[0]["area_ha"] == plot["area_ha"]  # derived from the contour again
    rules = client.get(f"/api/v1/farms/{other['id']}/rules", headers=owner).json()
    assert [rule["plot_id"] for rule in rules if rule["name_en"] == "Dry plot"] == [plots[0]["id"]]


@pytest.mark.parametrize(
    ("rule_change", "code"),
    [
        ({"plot_code": "XX-99"}, "import_unknown_plot"),
        ({"params": {"op": "lt", "reference_range": 10}}, "rule_params_invalid"),
    ],
)
def test_import_refuses_broken_rules(client, owner, farm, plot, rule_change, code):
    rule = {
        "code": "R-01",
        "name_uk": "Суха ділянка",
        "name_en": "Dry plot",
        "weight": 40,
        "params": {"threshold": 20, "op": "lt", "reference_range": 10},
        **rule_change,
    }
    response = client.post(
        f"/api/v1/farms/{farm['id']}/import",
        json={"plots": [], "rules": [rule]},
        headers=owner,
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == code
    # Nothing of a refused import is saved.
    assert len(client.get(f"/api/v1/farms/{farm['id']}/rules", headers=owner).json()) == 9


def test_duplicate_plot_codes_are_refused(client, owner, farm):
    plots = [{"code": "A", "name": "A"}, {"code": "A", "name": "B"}]
    response = client.post(
        f"/api/v1/farms/{farm['id']}/import", json={"plots": plots}, headers=owner
    )
    assert response.status_code == 422


def test_geojson_round_trip(api, client, owner, farm, plot):
    response = client.get(f"/api/v1/farms/{farm['id']}/export/plots.geojson", headers=owner)
    assert response.headers["content-type"] == "application/geo+json"
    collection = response.json()
    (feature,) = collection["features"]
    assert feature["geometry"] == SQUARE_100M and feature["properties"]["name"] == "Шабо Північ"

    other = api.farm(owner, name="Нове господарство")
    imported = client.post(
        f"/api/v1/farms/{other['id']}/import/plots.geojson", json=collection, headers=owner
    )
    assert imported.status_code == 200 and imported.json()["plots_created"] == 1


def test_measurements_csv(api, client, owner, farm, plot):
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, 4, soil=25.0))
    period = {"from": BASE.isoformat(), "to": (BASE + timedelta(hours=1)).isoformat()}
    response = client.get(
        f"/api/v1/farms/{farm['id']}/export/measurements.csv", params=period, headers=owner
    )
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 4
    assert rows[1]["plot_code"] == "SH-01" and rows[1]["soil_moisture_pct"] == "25.40"
    assert rows[0]["measured_at_utc"] == BASE.isoformat() and rows[0]["leaf_is_wet"] == "false"

    too_long = {"from": BASE.isoformat(), "to": (BASE + timedelta(days=40)).isoformat()}
    url = f"/api/v1/farms/{farm['id']}/export/measurements.csv"
    assert client.get(url, params=too_long, headers=owner).status_code == 422


def test_export_needs_agronomist(api, client, owner, farm):
    api.add_member(owner, farm["id"], api.register("viewer@vineyard.ua")["email"], "viewer")
    viewer = api.login("viewer@vineyard.ua")
    assert client.get(f"/api/v1/farms/{farm['id']}/export", headers=viewer).status_code == 403
    stranger = api.user("stranger@vineyard.ua")
    assert client.get(f"/api/v1/farms/{farm['id']}/export", headers=stranger).status_code == 404


def test_exports_and_imports_are_audited(api, client, owner, farm, plot):
    export(client, owner, farm["id"])
    client.post(f"/api/v1/farms/{farm['id']}/import", json={"plots": []}, headers=owner)
    admin = api.admin()
    assert [entry["details"] for entry in audit(client, admin, action="farm_exported")] == [
        {"format": "json"}
    ]
    assert len(audit(client, admin, action="farm_imported")) == 1


# ── Personal data ──


@pytest.fixture
def inspector(api, owner, farm) -> dict:
    headers = api.user("inspector@vineyard.ua", name="Ігор Оглядач")
    api.add_member(owner, farm["id"], "inspector@vineyard.ua", "inspector")
    return headers


def test_personal_data_export(client, owner, farm, plot, inspector):
    me = client.get("/api/v1/users/me", headers=inspector).json()
    client.post(
        f"/api/v1/farms/{farm['id']}/inspections",
        json=inspection_body(plot["id"]),
        headers=inspector,
    )
    create_task(client, owner, farm["id"], plot["id"], assignee_id=me["id"])

    data = client.get("/api/v1/users/me/export", headers=inspector).json()
    assert data["profile"]["email"] == "inspector@vineyard.ua"
    assert data["memberships"] == [
        {"farm_id": farm["id"], "farm_name": farm["name"], "role": "inspector"}
    ]
    assert len(data["inspections"]) == 1 and len(data["assigned_tasks"]) == 1
    assert [entry["action"] for entry in data["audit"]] == ["login"]


def delete_me(client, headers: dict, password: str = PASSWORD):
    return client.request(
        "DELETE", "/api/v1/users/me", json={"password": password}, headers=headers
    )


def test_account_deletion_erases_personal_data(api, client, owner, farm, plot, inspector):
    me = client.get("/api/v1/users/me", headers=inspector).json()
    task = create_task(client, owner, farm["id"], plot["id"], assignee_id=me["id"])
    assert delete_me(client, inspector, "wrong").status_code == 422

    assert delete_me(client, inspector).status_code == 204
    assert client.get("/api/v1/users/me", headers=inspector).status_code == 401
    login = {"email": "inspector@vineyard.ua", "password": PASSWORD}
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
    members = client.get(f"/api/v1/farms/{farm['id']}/members", headers=owner).json()
    assert [member["email"] for member in members] == ["owner@vineyard.ua"]
    reloaded = client.get(f"/api/v1/inspection-tasks/{task['id']}", headers=owner).json()
    assert reloaded["assignee_id"] is None  # the open task can be given to someone else

    admin = api.admin()
    (account,) = client.get(
        "/api/v1/admin/users", params={"search": me["id"].replace("-", "")}, headers=admin
    ).json()
    assert account["full_name"] == "Deleted user" and not account["is_active"]
    entries = audit(client, admin, user_id=me["id"])
    assert entries[0]["action"] == "user_deleted"
    assert all(entry["ip_address"] is None for entry in entries)
    # The e-mail is free again for a new account.
    api.register("inspector@vineyard.ua")


def test_last_owner_cannot_leave(client, owner, farm):
    response = delete_me(client, {**owner, "Accept-Language": "en"})
    assert response.status_code == 409
    assert response.json()["error"]["message"] == (
        f"First appoint another owner or delete the farm: {farm['name']}"
    )


def test_last_admin_cannot_leave(api, client):
    admin = api.admin()
    response = delete_me(client, admin)
    assert response.status_code == 409 and response.json()["error"]["code"] == "last_admin"
