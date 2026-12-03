"""Registration, login, tokens, profile and localized errors."""

from tests.conftest import PASSWORD


def test_register_requires_consent(client):
    body = {"email": "a@vineyard.ua", "password": PASSWORD, "full_name": "Анна", "consent": False}
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "consent_required"


def test_register_stores_consent_and_defaults(api):
    user = api.register("b@vineyard.ua")
    assert user["consent_given_at"] is not None
    assert user["locale"] == "uk"
    assert user["timezone"] == "Europe/Kyiv"
    assert "password" not in user and "password_hash" not in user


def test_duplicate_email_is_rejected_case_insensitively(api, client):
    api.register("c@vineyard.ua")
    body = {"email": "C@Vineyard.UA", "password": PASSWORD, "full_name": "Copy", "consent": True}
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


def test_error_messages_are_localized(client):
    body = {"email": "nobody@vineyard.ua", "password": "wrong-password"}
    uk = client.post("/api/v1/auth/login", json=body, headers={"Accept-Language": "uk-UA,uk;q=0.9"})
    en = client.post("/api/v1/auth/login", json=body, headers={"Accept-Language": "en-US,en;q=0.8"})
    assert uk.status_code == en.status_code == 401
    assert uk.json()["error"]["message"] == "Неправильна електронна адреса або пароль"
    assert en.json()["error"]["message"] == "Incorrect email or password"
    assert en.headers["Content-Language"] == "en"


def test_login_me_and_profile_update(api, client):
    headers = api.user("d@vineyard.ua")
    me = client.get("/api/v1/users/me", headers=headers)
    assert me.status_code == 200 and me.json()["email"] == "d@vineyard.ua"

    changed = client.patch(
        "/api/v1/users/me",
        json={"locale": "en", "unit_system": "imperial", "timezone": "America/New_York"},
        headers=headers,
    )
    assert changed.status_code == 200
    assert changed.json()["unit_system"] == "imperial"

    bad_zone = client.patch("/api/v1/users/me", json={"timezone": "Mars/Olympus"}, headers=headers)
    assert bad_zone.status_code == 422


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/v1/users/me").status_code == 401
    bad = client.get("/api/v1/users/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "token_invalid"


def test_refresh_token_rotation_and_logout(api, client):
    api.register("e@vineyard.ua")
    tokens = client.post(
        "/api/v1/auth/login", json={"email": "e@vineyard.ua", "password": PASSWORD}
    ).json()

    first = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert first.status_code == 200
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401  # a refresh token works only once

    new_pair = first.json()
    headers = {"Authorization": f"Bearer {new_pair['access_token']}"}
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    after_logout = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_pair["refresh_token"]}
    )
    assert after_logout.status_code == 401


def test_password_change_ends_sessions(api, client):
    api.register("f@vineyard.ua")
    credentials = {"email": "f@vineyard.ua", "password": PASSWORD}
    tokens = client.post("/api/v1/auth/login", json=credentials).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    body = {"current_password": PASSWORD, "new_password": "New-Vine-Secret-43"}
    changed = client.post("/api/v1/auth/change-password", json=body, headers=headers)
    assert changed.status_code == 204

    old_session = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert old_session.status_code == 401
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 401
    credentials["password"] = "New-Vine-Secret-43"
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200


def test_password_change_needs_current_password(api, client):
    headers = api.user("g@vineyard.ua")
    url = "/api/v1/auth/change-password"
    wrong = {"current_password": "wrong", "new_password": "New-Vine-Secret-43"}
    response = client.post(url, json=wrong, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "wrong_password"
    short = {"current_password": PASSWORD, "new_password": "short"}
    assert client.post(url, json=short, headers=headers).status_code == 422
    assert client.post(url, json=wrong).status_code == 401
    assert api.login("g@vineyard.ua")  # the old password still works


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["database"] == "ok"
