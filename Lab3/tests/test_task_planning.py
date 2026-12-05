"""Automatic inspection tasks with priority, repeat protection and notifications (BL-5, BL-6)."""

from datetime import datetime, timedelta

import pytest

from tests.scenarios import BASE, detect, plan, readings

DRY_HOURS = 8
NOW = BASE + timedelta(hours=DRY_HOURS)


@pytest.fixture
def dry_plot(api, owner, farm) -> dict:
    """Soil moisture of about 12 % for eight hours triggers rule R-01."""
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, DRY_HOURS * 4, soil=12.0))
    detect(farm["id"], NOW)
    return plot


def tasks(client, owner, farm_id: str) -> list[dict]:
    response = client.get(f"/api/v1/farms/{farm_id}/inspection-tasks", headers=owner)
    assert response.status_code == 200, response.text
    return response.json()


def close(client, headers: dict, task_id: int) -> datetime:
    """Inspect and close a task; returns the moment it was closed."""
    response = None
    for body in ({"to_status": "in_progress"}, {"to_status": "closed", "result": "confirmed"}):
        response = client.post(
            f"/api/v1/inspection-tasks/{task_id}/status", json=body, headers=headers
        )
        assert response.status_code == 200, response.text
    return datetime.fromisoformat(response.json()["closed_at"])


def test_task_is_created_with_explained_priority(client, owner, farm, dry_plot):
    result = plan(farm["id"], NOW)
    assert (result.created, result.notified) == (1, 1)

    (task,) = tasks(client, owner, farm["id"])
    assert task["source"] == "rule" and task["status"] == "new"
    assert task["title"] == "Перевірити ділянку P-01: R-01"
    # 40 · 0.79 · (1 + 8/24) · Kd 1.5 (never checked) · Kv 1 = 63.2 → critical
    assert float(task["priority_score"]) == 63.2 and task["priority_level"] == "critical"
    assert datetime.fromisoformat(task["due_at"]) == NOW + timedelta(hours=12)
    (item,) = task["priority_breakdown"]["events"]
    assert item["rule_code"] == "R-01" and item["contribution"] == 42.13


def test_next_run_updates_the_same_task(client, owner, farm, dry_plot):
    plan(farm["id"], NOW)
    later = NOW + timedelta(hours=1)
    repeated = plan(farm["id"], later)
    assert (repeated.created, repeated.updated, repeated.notified) == (0, 1, 0)
    (task,) = tasks(client, owner, farm["id"])
    assert float(task["priority_score"]) > 63.2  # the event lasts longer now


def test_checked_plot_is_not_raised_again_within_a_day(client, owner, farm, dry_plot):
    plan(farm["id"], NOW)
    (task,) = tasks(client, owner, farm["id"])
    closed_at = close(client, owner, task["id"])

    soon = plan(farm["id"], closed_at + timedelta(hours=2))
    assert (soon.created, soon.suppressed) == (0, 1)

    next_day = plan(farm["id"], closed_at + timedelta(hours=25))
    assert next_day.created == 1
    newest = next(item for item in tasks(client, owner, farm["id"]) if item["status"] == "new")
    assert newest["priority_breakdown"]["recency_factor"] == 1.04  # checked a day ago


def test_notification_is_localized_and_can_be_read(api, client, owner, farm, dry_plot):
    plan(farm["id"], NOW)
    (task,) = tasks(client, owner, farm["id"])

    url = "/api/v1/users/me/notifications"
    (ukrainian,) = client.get(url, headers=owner).json()
    assert ukrainian["message"].startswith(f"Критичний пріоритет: T-{task['id']} на ділянці P-01")
    (english,) = client.get(url, headers={**owner, "Accept-Language": "en"}).json()
    assert (
        english["message"] == f"Critical priority: T-{task['id']} on plot P-01, inspect within 12 h"
    )

    stranger = api.user("stranger@vineyard.ua")
    foreign = client.post(f"/api/v1/notifications/{english['id']}/read", headers=stranger)
    assert foreign.status_code == 404

    read = client.post(f"/api/v1/notifications/{english['id']}/read", headers=owner)
    assert read.status_code == 200 and read.json()["read_at"] is not None
    assert client.get(url, params={"unread_only": True}, headers=owner).json() == []


def test_urgent_task_is_listed_before_manual_one(client, owner, farm, dry_plot):
    manual = {"plot_id": dry_plot["id"], "title": "Плановий огляд"}
    client.post(f"/api/v1/farms/{farm['id']}/inspection-tasks", json=manual, headers=owner)
    plan(farm["id"], NOW)
    assert [task["source"] for task in tasks(client, owner, farm["id"])] == ["rule", "manual"]
