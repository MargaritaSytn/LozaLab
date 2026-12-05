"""System settings changed by an administrator at run time (IR-15)."""

from datetime import timedelta

import pytest

from scripts import worker
from tests.scenarios import BASE, detect, plan, readings
from tests.test_admin import audit, user_id

URL = "/api/v1/admin/settings"
DRY_HOURS = 8
NOW = BASE + timedelta(hours=DRY_HOURS)


@pytest.fixture
def admin(api) -> dict[str, str]:
    return api.admin()


def change(client, admin: dict, **values: object) -> dict:
    """Send the current settings back with some values replaced."""
    body = {**client.get(URL, headers=admin).json(), **values}
    response = client.put(URL, json=body, headers=admin)
    assert response.status_code == 200, response.text
    return response.json()


def test_defaults_before_first_save(client, admin):
    settings = client.get(URL, headers=admin).json()
    assert settings["updated_at"] is None and settings["updated_by"] is None
    assert (settings["processing_interval_min"], settings["detection_window_h"]) == (15, 48)
    assert settings["notification_levels"] == ["high", "critical"]
    codes = [template["code"] for template in settings["rule_templates"]]
    assert codes == [f"R-0{number}" for number in range(1, 10)]


def test_change_is_saved_and_audited(client, admin):
    saved = change(client, admin, summary_daily_limit=5, notification_levels=["critical"] * 2)
    assert saved["summary_daily_limit"] == 5 and saved["notification_levels"] == ["critical"]
    assert saved["updated_by"] == user_id(client, admin) and saved["updated_at"] is not None
    change(client, admin)  # nothing changed, so no second entry
    (entry,) = audit(client, admin, action="settings_changed")
    assert entry["details"] == {"changed": ["summary_daily_limit", "notification_levels"]}


@pytest.mark.parametrize(
    ("template_change", "field"),
    [
        ({"code": "R-42"}, "code"),
        ({"params": {"threshold": 18, "op": "below", "reference_range": 10}}, "op"),
        ({"params": {"op": "lt", "reference_range": 10}}, "threshold"),
    ],
)
def test_broken_rule_template_is_refused(client, admin, template_change, field):
    templates = client.get(URL, headers=admin).json()["rule_templates"]
    templates[0] = {**templates[0], **template_change}
    response = client.put(
        URL,
        json={"rule_templates": templates},
        headers={**admin, "Accept-Language": "en"},
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "rule_template_invalid"
    assert error["message"].endswith(f"invalid parameters: {field}")


@pytest.mark.parametrize(
    "values",
    [
        {"processing_interval_min": 0},
        {"repeat_severity_rise": 1.5},
        {"rule_templates": []},
        {"notification_levels": ["urgent"]},
    ],
)
def test_out_of_range_values_are_refused(client, admin, values):
    body = {**client.get(URL, headers=admin).json(), **values}
    response = client.put(URL, json=body, headers=admin)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_duplicate_template_codes_are_refused(client, admin):
    templates = client.get(URL, headers=admin).json()["rule_templates"]
    response = client.put(URL, json={"rule_templates": templates + templates[:1]}, headers=admin)
    assert response.status_code == 422


def test_only_admin_reads_settings(client, owner):
    assert client.get(URL, headers=owner).status_code == 403
    assert client.put(URL, json={}, headers=owner).status_code == 403


def test_new_farm_gets_current_templates(api, client, owner, admin):
    templates = client.get(URL, headers=admin).json()["rule_templates"]
    low_soil = {**templates[0], "params": {**templates[0]["params"], "threshold": 20}}
    change(client, admin, rule_templates=[low_soil, *templates[1:8]])  # without R-09

    farm = api.farm(owner)
    rules = client.get(f"/api/v1/farms/{farm['id']}/rules", headers=owner).json()
    assert [rule["code"] for rule in rules] == [f"R-0{number}" for number in range(1, 9)]
    assert rules[0]["params"]["threshold"] == 20


def test_summary_daily_limit(client, owner, farm, admin):
    change(client, admin, summary_daily_limit=1)
    url = f"/api/v1/farms/{farm['id']}/summaries"
    period = {"period_start": BASE.isoformat(), "period_end": NOW.isoformat()}
    assert client.post(url, json=period, headers=owner).status_code == 201
    response = client.post(url, json=period, headers={**owner, "Accept-Language": "en"})
    assert response.status_code == 429
    assert response.json()["error"]["message"] == (
        "The farm has already requested 1 summaries in the last 24 hours"
    )


def test_notification_levels_apply_to_planning(api, client, owner, farm, admin):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, DRY_HOURS * 4, soil=12.0))
    change(client, admin, notification_levels=[])
    detect(farm["id"], NOW)
    result = plan(farm["id"], NOW)
    assert (result.created, result.notified) == (1, 0)


def test_worker_reads_interval_before_each_pause(client, admin):
    assert worker.current_interval_s() == 15 * 60
    change(client, admin, processing_interval_min=5)
    assert worker.current_interval_s() == 5 * 60
