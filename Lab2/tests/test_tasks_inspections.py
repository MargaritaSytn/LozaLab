"""Inspection tasks (life cycle, history), routes, inspection journal and photos."""

import uuid

import pytest

PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


@pytest.fixture
def plot(api, owner, farm):
    return api.plot(owner, farm["id"])


@pytest.fixture
def inspector(api, owner, farm):
    headers = api.user("inspector@vineyard.ua", name="Ігор Оглядач")
    api.add_member(owner, farm["id"], "inspector@vineyard.ua", "inspector")
    return headers


def create_task(client, headers, farm_id, plot_id, title="Перевірити вологість ґрунту", **extra):
    response = client.post(
        f"/api/v1/farms/{farm_id}/inspection-tasks",
        json={"plot_id": plot_id, "title": title, **extra},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def change_status(client, headers, task_id, to_status, **extra):
    return client.post(
        f"/api/v1/inspection-tasks/{task_id}/status",
        json={"to_status": to_status, **extra},
        headers=headers,
    )


def test_task_life_cycle_and_history(client, owner, farm, plot, inspector):
    task = create_task(client, owner, farm["id"], plot["id"])
    assert task["status"] == "new" and task["ref"] == f"T-{task['id']}"

    assert change_status(client, inspector, task["id"], "in_progress").status_code == 200
    no_result = change_status(client, inspector, task["id"], "closed")
    assert no_result.status_code == 422 and no_result.json()["error"]["code"] == "result_required"

    closed = change_status(
        client,
        inspector,
        task["id"],
        "closed",
        result="confirmed",
        result_comment="Ґрунт сухий у верхньому шарі",
    )
    assert closed.status_code == 200
    assert closed.json()["closed_at"] is not None and closed.json()["result"] == "confirmed"

    reopen = change_status(client, owner, task["id"], "new")
    assert reopen.status_code == 409 and reopen.json()["error"]["code"] == "invalid_transition"

    history = client.get(f"/api/v1/inspection-tasks/{task['id']}/history", headers=owner).json()
    assert [(h["from_status"], h["to_status"]) for h in history] == [
        (None, "new"),
        ("new", "in_progress"),
        ("in_progress", "closed"),
    ]


def test_inspector_cannot_cancel_or_plan(client, owner, farm, plot, inspector):
    task = create_task(client, owner, farm["id"], plot["id"])
    assert change_status(client, inspector, task["id"], "cancelled").status_code == 403
    assert change_status(client, owner, task["id"], "cancelled").status_code == 200


def test_assignee_must_be_member(api, client, owner, farm, plot):
    outsider = api.register("outsider@vineyard.ua")
    response = client.post(
        f"/api/v1/farms/{farm['id']}/inspection-tasks",
        json={"plot_id": plot["id"], "title": "Огляд", "assignee_id": outsider["id"]},
        headers=owner,
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == "assignee_invalid"


def test_tasks_filtered_by_status(client, owner, farm, plot):
    first = create_task(client, owner, farm["id"], plot["id"], title="Перша")
    create_task(client, owner, farm["id"], plot["id"], title="Друга")
    change_status(client, owner, first["id"], "cancelled")
    response = client.get(
        f"/api/v1/farms/{farm['id']}/inspection-tasks",
        params={"status": ["new", "planned"]},
        headers=owner,
    )
    assert [task["title"] for task in response.json()] == ["Друга"]


def test_route_keeps_order_and_validates_tasks(api, client, owner, farm, plot):
    tasks = [
        create_task(client, owner, farm["id"], plot["id"], title=f"Огляд {i}")["id"]
        for i in range(3)
    ]
    body = {
        "name": "Ранковий обхід",
        "planned_date": "2026-05-04",
        "task_ids": [tasks[2], tasks[0], tasks[1]],
    }
    route = client.post(f"/api/v1/farms/{farm['id']}/routes", json=body, headers=owner)
    assert route.status_code == 201, route.text
    assert [stop["task_id"] for stop in route.json()["stops"]] == [tasks[2], tasks[0], tasks[1]]

    reordered = client.patch(
        f"/api/v1/routes/{route.json()['id']}", json={"task_ids": [tasks[1]]}, headers=owner
    )
    assert [stop["task_id"] for stop in reordered.json()["stops"]] == [tasks[1]]

    duplicate = client.post(
        f"/api/v1/farms/{farm['id']}/routes",
        json={**body, "task_ids": [tasks[0], tasks[0]]},
        headers=owner,
    )
    assert duplicate.status_code == 422

    other_owner = api.user("other@vineyard.ua")
    other_farm = api.farm(other_owner, name="Інше господарство")
    foreign = client.post(
        f"/api/v1/farms/{other_farm['id']}/routes", json=body, headers=other_owner
    )
    assert foreign.status_code == 422 and foreign.json()["error"]["code"] == "task_other_farm"


def inspection_body(plot_id: str, **extra) -> dict:
    return {
        "client_uuid": str(uuid.uuid4()),
        "plot_id": plot_id,
        "observed_at": "2026-05-04T07:20:00+03:00",
        "latitude": 46.13041,
        "longitude": 30.38072,
        "gps_accuracy_m": 4.5,
        "phenological_stage": "BBCH 15",
        "notes": "Листя без видимих змін, ґрунт сухий",
        **extra,
    }


def test_offline_sync_is_idempotent(client, farm, plot, inspector):
    body = inspection_body(plot["id"])
    first = client.post(f"/api/v1/farms/{farm['id']}/inspections", json=body, headers=inspector)
    again = client.post(f"/api/v1/farms/{farm['id']}/inspections", json=body, headers=inspector)
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    assert first.json()["observed_at"].startswith("2026-05-04T04:20:00")  # stored in UTC


def test_inspection_links_must_belong_to_farm(api, client, farm, inspector):
    other_owner = api.user("other@vineyard.ua")
    other_farm = api.farm(other_owner, name="Чуже")
    foreign_plot = api.plot(other_owner, other_farm["id"])
    response = client.post(
        f"/api/v1/farms/{farm['id']}/inspections",
        json=inspection_body(foreign_plot["id"]),
        headers=inspector,
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == "plot_other_farm"


def test_photo_upload_download_and_delete(client, owner, farm, plot, inspector):
    inspection = client.post(
        f"/api/v1/farms/{farm['id']}/inspections",
        json=inspection_body(plot["id"]),
        headers=inspector,
    ).json()
    url = f"/api/v1/inspections/{inspection['id']}/photos"

    fake = client.post(
        url, files={"file": ("vine.jpg", b"not an image", "image/jpeg")}, headers=inspector
    )
    assert fake.status_code == 415  # the declared type is ignored, real bytes are checked

    uploaded = client.post(
        url,
        files={"file": ("vine.png", PNG_1X1, "image/png")},
        data={"taken_at": "2026-05-04T07:21:00+03:00"},
        headers=inspector,
    )
    assert uploaded.status_code == 201, uploaded.text
    photo = uploaded.json()
    assert photo["content_type"] == "image/png" and photo["size_bytes"] == len(PNG_1X1)

    listed = client.get(f"/api/v1/inspections/{inspection['id']}", headers=owner).json()
    assert [p["id"] for p in listed["photos"]] == [photo["id"]]

    download = client.get(f"/api/v1/photos/{photo['id']}", headers=owner)
    assert download.status_code == 200 and download.content == PNG_1X1

    assert client.delete(f"/api/v1/photos/{photo['id']}", headers=inspector).status_code == 204
    assert client.get(f"/api/v1/photos/{photo['id']}", headers=owner).status_code == 404


def test_cascade_delete_of_farm(api, client, owner, farm, plot, inspector):
    create_task(client, owner, farm["id"], plot["id"])
    client.post(
        f"/api/v1/farms/{farm['id']}/inspections",
        json=inspection_body(plot["id"]),
        headers=inspector,
    )
    assert client.delete(f"/api/v1/farms/{farm['id']}", headers=owner).status_code == 204
    assert client.get(f"/api/v1/farms/{farm['id']}/inspections", headers=owner).status_code == 404
