"""Farms, roles of members and plots."""

SQUARE_100M = {
    # About 100 m x 100 m near Shabo, Odesa region (≈ 1 ha).
    "type": "Polygon",
    "coordinates": [
        [
            [30.3800, 46.1300],
            [30.3812966, 46.1300],
            [30.3812966, 46.1308993],
            [30.3800, 46.1308993],
            [30.3800, 46.1300],
        ]
    ],
}


def test_create_farm_makes_owner_and_copies_default_rules(client, owner, farm):
    assert farm["my_role"] == "owner"
    rules = client.get(f"/api/v1/farms/{farm['id']}/rules", headers=owner).json()
    assert [rule["code"] for rule in rules] == [f"R-0{i}" for i in range(1, 10)]
    frost = next(rule for rule in rules if rule["code"] == "R-04")
    assert frost["weight"] == 50 and frost["params"]["threshold"] == 1


def test_list_farms_shows_only_own_farms(api, client, owner, farm):
    stranger = api.user("stranger@vineyard.ua")
    assert client.get("/api/v1/farms", headers=stranger).json() == []
    # A non-member gets 404, so the farm's existence is not disclosed.
    assert client.get(f"/api/v1/farms/{farm['id']}", headers=stranger).status_code == 404


def test_roles_limit_actions(api, client, owner, farm):
    viewer = api.user("viewer@vineyard.ua")
    api.add_member(owner, farm["id"], "viewer@vineyard.ua", "viewer")
    assert client.get(f"/api/v1/farms/{farm['id']}/plots", headers=viewer).status_code == 200
    forbidden = client.post(
        f"/api/v1/farms/{farm['id']}/plots", json={"code": "X", "name": "X"}, headers=viewer
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"


def test_last_owner_cannot_be_removed(api, client, owner, farm):
    me = client.get("/api/v1/users/me", headers=owner).json()
    response = client.delete(f"/api/v1/farms/{farm['id']}/members/{me['id']}", headers=owner)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "last_owner"


def test_members_list_and_role_change(api, client, owner, farm):
    api.register("agro@vineyard.ua", name="Андрій Агроном")
    api.add_member(owner, farm["id"], "agro@vineyard.ua", "inspector")
    members = client.get(f"/api/v1/farms/{farm['id']}/members", headers=owner).json()
    agro = next(m for m in members if m["email"] == "agro@vineyard.ua")
    response = client.patch(
        f"/api/v1/farms/{farm['id']}/members/{agro['user_id']}",
        json={"role": "agronomist"},
        headers=owner,
    )
    assert response.status_code == 204
    duplicate = client.post(
        f"/api/v1/farms/{farm['id']}/members",
        json={"email": "agro@vineyard.ua", "role": "viewer"},
        headers=owner,
    )
    assert duplicate.status_code == 409


def test_plot_geometry_is_derived_from_contour(client, owner, farm):
    body = {
        "code": "SH-01",
        "name": "Шабо Північ",
        "grape_variety": "Telti-Kuruk",
        "contour": SQUARE_100M,
    }
    response = client.post(f"/api/v1/farms/{farm['id']}/plots", json=body, headers=owner)
    assert response.status_code == 201, response.text
    plot = response.json()
    assert abs(float(plot["area_ha"]) - 1.0) < 0.02
    assert abs(plot["area_acres"] - 2.47) < 0.06
    assert abs(float(plot["centroid_lat"]) - 46.13045) < 1e-4
    assert abs(float(plot["centroid_lon"]) - 30.38065) < 1e-4


def test_invalid_contour_is_rejected(client, owner, farm):
    open_ring = {
        "type": "Polygon",
        "coordinates": [[[30.1, 46.1], [30.2, 46.1], [30.2, 46.2], [30.1, 46.25]]],
    }
    response = client.post(
        f"/api/v1/farms/{farm['id']}/plots",
        json={"code": "B", "name": "B", "contour": open_ring},
        headers=owner,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_plot_code_is_unique_within_farm(api, client, owner, farm):
    api.plot(owner, farm["id"], code="P-01")
    response = client.post(
        f"/api/v1/farms/{farm['id']}/plots", json={"code": "P-01", "name": "Дубль"}, headers=owner
    )
    assert response.status_code == 409


def test_plots_are_sorted_by_ukrainian_alphabet(api, client, owner, farm):
    for index, name in enumerate(["Шабо", "Ізмаїльська", "Ґрунтова", "Абрикосова"]):
        api.plot(owner, farm["id"], code=f"P-{index}", name=name)
    response = client.get(
        f"/api/v1/farms/{farm['id']}/plots", headers={**owner, "Accept-Language": "uk"}
    )
    assert [plot["name"] for plot in response.json()] == [
        "Абрикосова",
        "Ґрунтова",
        "Ізмаїльська",
        "Шабо",
    ]
    assert response.headers["X-Total-Count"] == "4"


def test_plot_update_and_delete(api, client, owner, farm):
    plot = api.plot(owner, farm["id"])
    updated = client.patch(
        f"/api/v1/plots/{plot['id']}", json={"importance_factor": "1.2"}, headers=owner
    )
    assert updated.status_code == 200 and updated.json()["importance_factor"] == "1.20"
    too_high = client.patch(
        f"/api/v1/plots/{plot['id']}", json={"importance_factor": "1.5"}, headers=owner
    )
    assert too_high.status_code == 422
    assert client.delete(f"/api/v1/plots/{plot['id']}", headers=owner).status_code == 204
    assert client.get(f"/api/v1/plots/{plot['id']}", headers=owner).status_code == 404
