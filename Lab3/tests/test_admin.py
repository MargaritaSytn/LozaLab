"""Administration of users and farms, system statistics and the audit log (IR-15, IR-19)."""

import pytest

from app.db.session import SessionLocal
from app.models import User
from scripts import create_admin
from tests.conftest import PASSWORD
from tests.scenarios import BASE, readings

ADMIN = "/api/v1/admin"


@pytest.fixture
def admin(api) -> dict[str, str]:
    return api.admin()


def user_id(client, headers: dict) -> str:
    return client.get("/api/v1/users/me", headers=headers).json()["id"]


def audit(client, admin: dict, **filters: str) -> list[dict]:
    response = client.get(f"{ADMIN}/audit-log", params=filters, headers=admin)
    assert response.status_code == 200, response.text
    return response.json()


def test_user_list_with_search_filters_and_sorting(api, client, admin):
    api.register("ivan@vineyard.ua", name="Іван Бондар")
    api.register("anna@vineyard.ua", name="Анна Шевчук")
    api.register("percent_100@vineyard.ua", name="Ґанна Олійник")

    response = client.get(f"{ADMIN}/users", params={"sort": "name"}, headers=admin)
    assert response.headers["X-Total-Count"] == "4"
    # Ukrainian alphabetical order: А, Ґ (after Г), І (after И).
    names = [user["full_name"] for user in response.json()]
    assert names == ["Адміністратор", "Анна Шевчук", "Ґанна Олійник", "Іван Бондар"]

    found = client.get(f"{ADMIN}/users", params={"search": "НН"}, headers=admin).json()
    assert {user["email"] for user in found} == {"anna@vineyard.ua", "percent_100@vineyard.ua"}
    # "_" is matched literally, not as "any character".
    underscore = client.get(f"{ADMIN}/users", params={"search": "t_1"}, headers=admin).json()
    assert [user["email"] for user in underscore] == ["percent_100@vineyard.ua"]

    admins = client.get(f"{ADMIN}/users", params={"is_system_admin": True}, headers=admin)
    assert [user["email"] for user in admins.json()] == ["admin@vineyard.ua"]


def test_blocking_ends_all_sessions(api, client, admin):
    api.register("worker@vineyard.ua")
    tokens = client.post(
        "/api/v1/auth/login", json={"email": "worker@vineyard.ua", "password": PASSWORD}
    ).json()
    worker = {"Authorization": f"Bearer {tokens['access_token']}"}

    response = client.patch(
        f"{ADMIN}/users/{user_id(client, worker)}", json={"is_active": False}, headers=admin
    )
    assert response.status_code == 200 and response.json()["is_active"] is False

    assert client.get("/api/v1/users/me", headers=worker).status_code == 401
    refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "worker@vineyard.ua", "password": PASSWORD},
        headers={"Accept-Language": "en"},
    )
    assert login.status_code == 401 and login.json()["error"]["code"] == "user_inactive"


def test_unblocking_and_admin_rights_are_audited(api, client, admin):
    worker = api.user("worker@vineyard.ua")
    worker_id = user_id(client, worker)
    url = f"{ADMIN}/users/{worker_id}"
    client.patch(url, json={"is_active": False}, headers=admin)
    client.patch(url, json={"is_active": True, "is_system_admin": True}, headers=admin)
    # Repeating the same values changes nothing and adds no entries.
    client.patch(url, json={"is_active": True}, headers=admin)

    entries = audit(client, admin, entity_type="user", user_id=user_id(client, admin))
    actions = [entry["action"] for entry in entries if entry["entity_id"] == worker_id]
    assert actions == ["admin_granted", "user_unblocked", "user_blocked"]  # newest first
    assert client.get(f"{ADMIN}/stats", headers=api.login("worker@vineyard.ua")).status_code == 200


def test_admin_cannot_change_own_flags(client, admin):
    response = client.patch(
        f"{ADMIN}/users/{user_id(client, admin)}",
        json={"is_system_admin": False},
        headers={**admin, "Accept-Language": "en"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "admin_self_change"


def test_unknown_user_is_not_found(client, admin):
    url = f"{ADMIN}/users/00000000-0000-0000-0000-000000000000"
    assert client.patch(url, json={"is_active": False}, headers=admin).status_code == 404


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/users"),
        ("patch", "/users/00000000-0000-0000-0000-000000000000"),
        ("get", "/farms"),
        ("get", "/stats"),
        ("get", "/audit-log"),
    ],
)
def test_administration_needs_admin(client, owner, method, path):
    response = client.request(method, f"{ADMIN}{path}", json={}, headers=owner)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "admin_required"
    assert client.request(method, f"{ADMIN}{path}", json={}).status_code == 401


def test_farm_list_with_counts(api, client, owner, farm, admin):
    plot = api.plot(owner, farm["id"])
    api.node(owner, farm["id"], plot["id"])
    api.add_member(owner, farm["id"], api.register("viewer@vineyard.ua")["email"], "viewer")
    (item,) = client.get(f"{ADMIN}/farms", headers=admin).json()
    assert item["name"] == farm["name"]
    assert (item["members"], item["plots"], item["nodes"]) == (2, 1, 1)


def test_system_stats(api, client, owner, farm, admin):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, 2, soil=25.0))
    stats = client.get(f"{ADMIN}/stats", headers=admin).json()
    assert (stats["users_total"], stats["administrators"], stats["farms"]) == (2, 1, 1)
    assert (stats["nodes_total"], stats["nodes_online"]) == (1, 1)
    assert stats["measurements_24h"] == 2 and stats["last_measurement_at"] is not None
    assert stats["active_events"] == 0 and stats["open_tasks_by_level"] == {}


def test_security_actions_are_recorded(api, client, owner, farm, admin):
    client.post("/api/v1/auth/login", json={"email": "owner@vineyard.ua", "password": "wrong"})
    member = api.register("agronomist@vineyard.ua")
    api.add_member(owner, farm["id"], member["email"], "agronomist")
    member_url = f"/api/v1/farms/{farm['id']}/members/{member['id']}"
    client.patch(member_url, json={"role": "viewer"}, headers=owner)
    client.delete(member_url, headers=owner)
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    client.post(f"/api/v1/nodes/{node['node']['id']}/rotate-key", headers=owner)

    owner_id = user_id(client, owner)
    actions = [entry["action"] for entry in audit(client, admin, user_id=owner_id)]
    assert actions == [
        "node_key_rotated",
        "member_removed",
        "member_role_changed",
        "member_added",
        "login_failed",
        "login",
    ]
    (failed,) = audit(client, admin, action="login_failed")
    assert failed["details"] == {"reason": "invalid_credentials"}
    assert failed["ip_address"] == "testclient"
    # Neither the attempted password nor the new device key gets into the log.
    log_text = str(audit(client, admin))
    assert "wrong" not in log_text and node["device_key"] not in log_text


def test_audit_log_period_filter(client, admin):
    future = audit(client, admin, **{"from": "2099-01-01T00:00:00Z"})
    assert future == []
    (login,) = audit(client, admin, action="login", to="2099-01-01T00:00:00Z")
    assert login["entity_type"] == "user"


def test_manual_processing_is_audited(client, admin):
    assert client.post(f"{ADMIN}/processing:run", headers=admin).json() == []
    (entry,) = audit(client, admin, action="processing_run")
    assert entry["details"] == {"farms": 0, "failed": 0}


def test_first_admin_from_console(api, capsys):
    api.register("first@vineyard.ua")
    assert create_admin.main(["first@vineyard.ua"]) == 0
    assert create_admin.main(["nobody@vineyard.ua"]) == 1
    assert "nobody@vineyard.ua" in capsys.readouterr().err
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="first@vineyard.ua").one()
        assert user.is_system_admin
