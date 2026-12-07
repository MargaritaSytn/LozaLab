"""Revocation of device keys and the key age report (IR-18)."""

from datetime import timedelta

from sqlalchemy import update

from app.core.security import utc_now
from app.db.session import SessionLocal
from app.models import SensorNode
from tests.scenarios import BASE, readings
from tests.test_admin import audit

REPORT = "/api/v1/admin/node-keys"


def test_revoked_key_is_refused_until_rotation(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    node_id = node["node"]["id"]

    revoked = client.post(f"/api/v1/nodes/{node_id}/revoke-key", headers=owner)
    assert revoked.status_code == 200, revoked.text
    response = client.post(
        f"/api/v1/nodes/{node_id}/measurements:batch",
        json={"measurements": readings(1, BASE, 1, soil=25.0)},
        headers={"X-Device-Key": node["device_key"]},
    )
    assert response.status_code == 401

    rotated = client.post(f"/api/v1/nodes/{node_id}/rotate-key", headers=owner).json()
    assert api.upload({**node, "device_key": rotated["device_key"]}, readings(1, BASE, 1, 25.0))


def test_only_agronomist_revokes(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.add_member(owner, farm["id"], api.register("viewer@vineyard.ua")["email"], "viewer")
    url = f"/api/v1/nodes/{node['node']['id']}/revoke-key"
    assert client.post(url, headers=api.login("viewer@vineyard.ua")).status_code == 403
    assert client.post(url, headers=api.user("stranger@vineyard.ua")).status_code == 404


def age_key(serial: str, days: int) -> None:
    with SessionLocal() as db:
        db.execute(
            update(SensorNode)
            .where(SensorNode.serial_number == serial)
            .values(key_issued_at=utc_now() - timedelta(days=days))
        )
        db.commit()


def test_key_age_report(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    for serial in ("VN-0001", "VN-0002", "VN-0003"):
        api.node(owner, farm["id"], plot["id"], serial=serial)
    age_key("VN-0001", 200)
    age_key("VN-0002", 10)
    nodes = client.get(f"/api/v1/farms/{farm['id']}/nodes", headers=owner).json()
    revoked_id = next(node["id"] for node in nodes if node["serial_number"] == "VN-0003")
    client.post(f"/api/v1/nodes/{revoked_id}/revoke-key", headers=owner)
    admin = api.admin()

    report = client.get(REPORT, headers=admin).json()
    assert [
        (item["serial_number"], item["key_age_days"], item["rotation_due"]) for item in report
    ] == [
        ("VN-0003", None, True),  # revoked: needs a new key
        ("VN-0001", 200, True),  # older than the default 180 days
        ("VN-0002", 10, False),
    ]
    assert report[0]["farm_name"] == farm["name"]
    due = client.get(REPORT, params={"only_due": True}, headers=admin).json()
    assert [item["serial_number"] for item in due] == ["VN-0003", "VN-0001"]
    (entry,) = audit(client, admin, action="node_key_revoked")
    assert entry["entity_id"] == revoked_id


def test_key_age_limit_comes_from_settings(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    api.node(owner, farm["id"], plot["id"])
    age_key("VN-0001", 10)
    admin = api.admin()
    settings = client.get("/api/v1/admin/settings", headers=admin).json()
    client.put(
        "/api/v1/admin/settings", json={**settings, "node_key_max_age_days": 7}, headers=admin
    )
    (item,) = client.get(REPORT, headers=admin).json()
    assert item["rotation_due"]


def test_report_needs_admin(client, owner):
    assert client.get(REPORT, headers=owner).status_code == 403
