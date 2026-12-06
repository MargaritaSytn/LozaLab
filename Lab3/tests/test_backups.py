"""Backups of the database and photos, restore and retention (IR-16)."""

import io
import json
import uuid
import zipfile
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.core.security import utc_now
from app.db.session import SessionLocal
from app.models import Photo
from app.services.backup_service import BackupService, backup_name, created_at_of
from app.services.storage import LocalFileStorage
from tests.conftest import PASSWORD
from tests.scenarios import BASE, readings
from tests.test_admin import audit
from tests.test_tasks_inspections import PNG_1X1, inspection_body

URL = "/api/v1/admin/backups"


@pytest.fixture
def admin(api) -> dict[str, str]:
    return api.admin()


@pytest.fixture
def service() -> Iterator[BackupService]:
    """The service with an empty folder of backups for every test."""
    with SessionLocal() as db:
        backups = BackupService(db, LocalFileStorage(get_settings().media_root))
        for info in backups.list_backups():
            backups.path_of(info.name).unlink()
        yield backups


def create(client, admin: dict) -> dict:
    response = client.post(URL, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()


def test_names_carry_the_time():
    now = utc_now()
    assert created_at_of(backup_name(now)) == now
    assert created_at_of("vcms-backup-20261207T101530123456Z.part") is None
    assert created_at_of("../vcms-backup-20261207T101530123456Z.zip") is None


def test_backup_contains_tables_manifest_and_photos(api, client, owner, farm, admin, service):
    plot = api.plot(owner, farm["id"])
    inspection = client.post(
        f"/api/v1/farms/{farm['id']}/inspections", json=inspection_body(plot["id"]), headers=owner
    ).json()
    photo = client.post(
        f"/api/v1/inspections/{inspection['id']}/photos",
        files={"file": ("vine.png", PNG_1X1, "image/png")},
        headers=owner,
    ).json()

    backup = create(client, admin)
    assert [item["name"] for item in client.get(URL, headers=admin).json()] == [backup["name"]]
    download = client.get(f"{URL}/{backup['name']}", headers=admin)
    assert download.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        users = archive.read("tables/users.jsonl").decode().splitlines()
        stored_photo = archive.read(f"media/{photo_key(photo['id'])}")
    assert manifest["tables"]["users"] == 2 and manifest["tables"]["plots"] == 1
    assert manifest["photos"] == 1 and stored_photo == PNG_1X1
    assert "refresh_tokens" not in manifest["tables"]  # sessions are not backed up
    assert {json.loads(line)["email"] for line in users} == {
        "owner@vineyard.ua",
        "admin@vineyard.ua",
    }


def photo_key(photo_id: str) -> str:
    with SessionLocal() as db:
        return db.get(Photo, uuid.UUID(photo_id)).storage_key


def test_restore_returns_the_saved_state(api, client, owner, farm, admin, service):
    plot = api.plot(owner, farm["id"])
    node = api.node(owner, farm["id"], plot["id"])
    api.upload(node, readings(1, BASE, 8, soil=25.0))
    backup = create(client, admin)

    client.patch(f"/api/v1/farms/{farm['id']}", json={"name": "Перейменоване"}, headers=owner)
    api.farm(owner, name="Друге господарство")
    restored = client.post(f"{URL}/{backup['name']}:restore", headers=admin)
    assert restored.status_code == 200, restored.text
    report = restored.json()
    assert report["tables"]["measurements"] == 8 and report["tables"]["farms"] == 1

    farms = client.get("/api/v1/farms", headers=owner).json()
    assert [item["name"] for item in farms] == [farm["name"]]
    # Identity sequences continue after the restored rows, so new rows get free ids.
    assert api.upload(node, readings(9, BASE + timedelta(hours=2), 4, soil=25.0))


def test_restore_brings_back_deleted_photo_file(client, owner, farm, admin, service, api):
    plot = api.plot(owner, farm["id"])
    inspection = client.post(
        f"/api/v1/farms/{farm['id']}/inspections", json=inspection_body(plot["id"]), headers=owner
    ).json()
    photo = client.post(
        f"/api/v1/inspections/{inspection['id']}/photos",
        files={"file": ("vine.png", PNG_1X1, "image/png")},
        headers=owner,
    ).json()
    backup = create(client, admin)
    assert client.delete(f"/api/v1/photos/{photo['id']}", headers=owner).status_code == 204

    report = client.post(f"{URL}/{backup['name']}:restore", headers=admin).json()
    assert report["photos"] == 1
    download = client.get(f"/api/v1/photos/{photo['id']}", headers=owner)
    assert download.status_code == 200 and download.content == PNG_1X1


def test_restore_ends_sessions_and_is_audited(api, client, owner, admin, service):
    tokens = client.post(
        "/api/v1/auth/login", json={"email": "owner@vineyard.ua", "password": PASSWORD}
    ).json()
    backup = create(client, admin)
    report = client.post(f"{URL}/{backup['name']}:restore", headers=admin).json()

    refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 401
    names = [item["name"] for item in client.get(URL, headers=admin).json()]
    assert names == [report["safety_backup"], backup["name"]]
    (entry,) = audit(client, admin, action="backup_restored")
    assert entry["entity_id"] == backup["name"]
    assert entry["details"] == {"safety_backup": report["safety_backup"]}


def rewrite_manifest(path: Path, **changes: object) -> Path:
    """A copy of the backup with a changed manifest, as if made by another version."""
    target = path.with_name(backup_name(utc_now()))
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(target, "w") as copy:
        for item in source.infolist():
            content = source.read(item)
            if item.filename == "manifest.json":
                content = json.dumps({**json.loads(content), **changes}).encode()
            copy.writestr(item, content)
    return target


def test_backup_of_other_schema_is_refused(client, owner, farm, admin, service):
    backup = create(client, admin)
    old = rewrite_manifest(service.path_of(backup["name"]), schema_revision="0006")
    response = client.post(f"{URL}/{old.name}:restore", headers={**admin, "Accept-Language": "en"})
    assert response.status_code == 409
    assert response.json()["error"]["message"] == (
        "The backup was made for another database schema version (0006)"
    )
    assert client.get("/api/v1/farms", headers=owner).json()[0]["id"] == farm["id"]


def test_damaged_backup_is_refused(client, admin, service):
    broken = service.root / backup_name(utc_now())
    broken.write_bytes(b"not a zip archive")
    response = client.post(f"{URL}/{broken.name}:restore", headers=admin)
    assert response.status_code == 409 and response.json()["error"]["code"] == "backup_damaged"


@pytest.mark.parametrize("name", ["missing.zip", "vcms-backup-20260101T000000000000Z.zip"])
def test_unknown_backup_is_not_found(client, admin, service, name):
    assert client.get(f"{URL}/{name}", headers=admin).status_code == 404
    assert client.post(f"{URL}/{name}:restore", headers=admin).status_code == 404


def test_only_admin_manages_backups(client, owner):
    assert client.post(URL, headers=owner).status_code == 403
    assert client.get(URL, headers=owner).status_code == 403


def make_backup_file(service: BackupService, age: timedelta) -> str:
    name = backup_name(utc_now() - age)
    service.root.mkdir(parents=True, exist_ok=True)
    (service.root / name).write_bytes(b"")
    return name


def test_retention_deletes_only_expired(service):
    expired = make_backup_file(service, timedelta(days=31))
    kept = make_backup_file(service, timedelta(days=29))
    assert service.prune(utc_now()) == [expired]
    assert [info.name for info in service.list_backups()] == [kept]


def test_daily_backup_by_the_worker(service):
    make_backup_file(service, timedelta(days=40))
    first = service.back_up_if_due(utc_now())
    assert first is not None
    assert service.back_up_if_due(utc_now()) is None  # one a day is enough
    assert [info.name for info in service.list_backups()] == [first.name]
