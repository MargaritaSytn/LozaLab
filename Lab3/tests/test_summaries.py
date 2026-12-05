"""Condition summaries: template text, validation and draft tasks (BL-8)."""

from datetime import timedelta

import pytest

from app.core.i18n import format_number
from app.models.enums import Metric, TaskResult, UnitSystem
from app.services.summary_builder import (
    ClosedTask,
    MetricChange,
    PlotEvents,
    SummaryFacts,
    compose_summary,
)
from app.services.summary_validation import forbidden_terms_in, parse_ref, summary_issues
from tests.scenarios import BASE, detect, plan, readings

DRY_HOURS = 8
NOW = BASE + timedelta(hours=DRY_HOURS)
PERIOD = {"period_start": BASE.isoformat(), "period_end": NOW.isoformat()}


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Ризик мілдью на ділянці", True),
        ("Потрібна доза 2 л/га", True),
        ("Рекомендовано обприскування", True),
        ("Botrytis bunch rot", True),
        ("Дозвіл на доступ до ділянки", False),
        ("Carrot protocol, key rotation", False),
        ("Низька вологість ґрунту", False),
    ],
)
def test_forbidden_terms(text, found):
    assert bool(forbidden_terms_in(text)) is found


def test_references_are_validated():
    assert parse_ref("E-12") == ("E", 12) and parse_ref("X-1") is None
    issues = summary_issues([("Ділянка P-01", ["E-1", "E-2"])], existing_refs={"E-1"})
    assert issues == ["unknown reference E-2"]


def test_number_format_follows_locale():
    assert format_number(12.5, "uk") == "12,5" and format_number(12.5, "en") == "12.5"
    assert format_number(1.2, "uk", signed=True) == "+1,2"
    assert format_number(-0.84, "en", signed=True) == "−0.8"


FACTS = SummaryFacts(
    plot_events=[PlotEvents("P-01", ["R-01"], ["Низька вологість ґрунту"], ["E-4"], 0.79)],
    metric_changes=[MetricChange("P-01", Metric.AIR_TEMPERATURE, 20.0, 18.5)],
    closed_tasks=[ClosedTask("T-2", "P-02", TaskResult.CONFIRMED, ["I-9"])],
    inspection_refs=["I-9"],
    drafts=[],
)


def test_compose_summary_in_two_languages():
    uk = compose_summary(FACTS, "uk", UnitSystem.METRIC, use_names=True)["items"]
    assert uk[0] == {
        "text": "Ділянка P-01: Низька вологість ґрунту; найвища серйозність 0,79",
        "refs": ["E-4"],
    }
    assert uk[1]["text"] == (
        "Ділянка P-01: температура повітря у середньому 20,0 °C "
        "(+1,5 °C порівняно з попереднім періодом)"
    )
    assert uk[2] == {
        "text": "Перевірку T-2 на ділянці P-02 закрито: умови підтверджено",
        "refs": ["T-2", "I-9"],
    }
    en = compose_summary(FACTS, "en", UnitSystem.IMPERIAL, use_names=False)["items"]
    assert en[0]["text"] == "Plot P-01: R-01; highest severity 0.79"  # codes, not names
    assert en[1]["text"].startswith("Plot P-01: average air temperature 68.0 °F (+2.7 °F")


@pytest.fixture
def dry_plot(api, owner, farm) -> dict:
    """Rule R-01 fired on the plot, but no task was planned for it yet."""
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, DRY_HOURS * 4, soil=12.0))
    detect(farm["id"], NOW)
    return plot


def request(client, headers: dict, farm_id: str) -> dict:
    response = client.post(f"/api/v1/farms/{farm_id}/summaries", json=PERIOD, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_summary_with_draft_task(client, owner, farm, dry_plot):
    summary = request(client, owner, farm["id"])
    assert summary["status"] == "ready" and summary["model_name"] == "template"
    events_item, soil_item, temperature_item = summary["content"]["items"]
    assert events_item["text"] == "Ділянка P-01: Низька вологість ґрунту; найвища серйозність 0,79"
    assert soil_item["text"] == "Ділянка P-01: вологість ґрунту у середньому 12,2 %"
    assert temperature_item["refs"] == []

    (draft,) = summary["content"]["draft_tasks"]
    assert draft["refs"] == events_item["refs"]
    task = client.get(f"/api/v1/inspection-tasks/{draft['ref'][2:]}", headers=owner).json()
    assert (task["status"], task["source"]) == ("draft", "summary")
    assert task["description"] == f"Активні події без завдання перевірки: {draft['refs'][0]}"


def test_draft_waits_for_agronomist(client, owner, farm, dry_plot):
    draft = request(client, owner, farm["id"])["content"]["draft_tasks"][0]
    # The planner does not raise its own task for events already proposed in a draft,
    # and a second summary does not propose them again.
    assert plan(farm["id"], NOW).created == 0
    assert request(client, owner, farm["id"])["content"]["draft_tasks"] == []

    response = client.post(
        f"/api/v1/inspection-tasks/{draft['ref'][2:]}/status",
        json={"to_status": "new"},
        headers=owner,
    )
    assert response.status_code == 200 and response.json()["status"] == "new"


def test_summary_in_english(client, owner, farm, dry_plot):
    summary = request(client, {**owner, "Accept-Language": "en"}, farm["id"])
    assert summary["locale"] == "en"
    assert summary["content"]["items"][0]["text"] == (
        "Plot P-01: Low soil moisture; highest severity 0.79"
    )


def test_forbidden_rule_name_falls_back_to_codes(client, owner, farm, dry_plot):
    rules = client.get(f"/api/v1/farms/{farm['id']}/rules", headers=owner).json()
    low_soil = next(rule for rule in rules if rule["code"] == "R-01")
    client.patch(f"/api/v1/rules/{low_soil['id']}", json={"name_uk": "Ризик мілдью"}, headers=owner)
    summary = request(client, owner, farm["id"])
    assert summary["status"] == "fallback"
    assert summary["content"]["items"][0]["text"].startswith("Ділянка P-01: R-01;")


def test_only_agronomist_requests_summary(api, client, owner, farm, dry_plot):
    api.add_member(owner, farm["id"], api.register("viewer@vineyard.ua")["email"], "viewer")
    viewer = api.login("viewer@vineyard.ua")
    url = f"/api/v1/farms/{farm['id']}/summaries"
    assert client.post(url, json=PERIOD, headers=viewer).status_code == 403
    stranger = api.user("stranger@vineyard.ua")
    assert client.post(url, json=PERIOD, headers=stranger).status_code == 404
