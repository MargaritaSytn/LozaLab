"""The processing chain, the background worker and its manual start by an administrator."""

import threading
from datetime import timedelta

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import SessionLocal
from app.services.detection_service import DetectionService
from app.services.processing_service import ProcessingService
from scripts import worker
from tests.scenarios import BASE, readings

DRY_HOURS = 8
NOW = BASE + timedelta(hours=DRY_HOURS)


@pytest.fixture
def dry_farm(api, owner, farm) -> dict:
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, DRY_HOURS * 4, soil=12.0))
    return farm


def test_chain_goes_from_readings_to_task(dry_farm):
    with SessionLocal() as db:
        report = ProcessingService(db).run_farm(dry_farm["id"], NOW)
    assert report.aggregate_rows > 0 and not report.failed
    assert (report.events_created, report.tasks_created, report.notifications) == (1, 1, 1)


def test_failure_of_one_farm_does_not_stop_others(api, owner, dry_farm, monkeypatch):
    api.farm(owner, name="Друге господарство")
    original = DetectionService.evaluate_farm

    def fail_for_dry_farm(self, farm_id, now):
        if str(farm_id) == dry_farm["id"]:
            raise SQLAlchemyError("connection lost")
        return original(self, farm_id, now)

    monkeypatch.setattr(DetectionService, "evaluate_farm", fail_for_dry_farm)
    with SessionLocal() as db:
        reports = {str(item.farm_id): item for item in ProcessingService(db).run_all(NOW)}
    assert reports[dry_farm["id"]].failed
    assert [item.failed for key, item in reports.items() if key != dry_farm["id"]] == [False]


def test_worker_single_pass(dry_farm):
    (report,) = worker.run_once()
    # The dry spell ended four hours ago, so the event is recorded as already closed.
    assert report.events_created == 1 and report.events_closed == 0


def test_worker_loop_stops_on_signal(monkeypatch):
    stop = threading.Event()
    passes = []

    def fake_pass():
        passes.append(1)
        stop.set()  # as if SIGTERM arrived during the pass

    monkeypatch.setattr(worker, "run_once", fake_pass)
    monkeypatch.setattr(worker, "back_up_if_due", lambda: None)
    worker.run_forever(stop, interval_s=lambda: 3600)
    assert passes == [1]


def test_only_admin_starts_processing(api, client, owner, dry_farm):
    url = "/api/v1/admin/processing:run"
    denied = client.post(url, headers={**owner, "Accept-Language": "en"})
    assert denied.status_code == 403
    assert denied.json()["error"]["message"] == "Only a system administrator can do this"

    response = client.post(url, headers=api.admin())
    assert response.status_code == 200, response.text
    (report,) = response.json()
    assert report["farm_id"] == dry_farm["id"] and report["events_created"] == 1
