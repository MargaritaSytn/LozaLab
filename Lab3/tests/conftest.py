"""Test fixtures: a real PostgreSQL database migrated with Alembic, and an API client.

Set ``VCMS_TEST_DATABASE_URL`` to an empty database, e.g.
``postgresql+psycopg://vcms:vcms@localhost:5432/vcms_test``.
"""

import os
import tempfile
from collections.abc import Iterator

TEST_DB_URL = os.environ.get(
    "VCMS_TEST_DATABASE_URL", "postgresql+psycopg://vcms:vcms@127.0.0.1:5432/vcms_test"
)
# Settings are read once, so the environment must be prepared before importing the app.
os.environ["VCMS_DATABASE_URL"] = TEST_DB_URL
os.environ["VCMS_JWT_SECRET"] = "secret-used-only-by-automated-tests"
os.environ["VCMS_MEDIA_ROOT"] = tempfile.mkdtemp(prefix="vcms-media-")
os.environ["VCMS_BACKUP_ROOT"] = tempfile.mkdtemp(prefix="vcms-backups-")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text, update  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402

PASSWORD = "Vine-Secret-42"


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    """Recreate the schema from scratch with the project's Alembic migrations."""
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    command.upgrade(Config("alembic.ini"), "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    """Each test starts with empty tables."""
    yield
    names = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class Api:
    """Small helper around the test client for common scenarios."""

    def __init__(self, client: TestClient) -> None:
        self.client = client

    def register(self, email: str, name: str = "Test User", **extra: object) -> dict:
        body = {"email": email, "password": PASSWORD, "full_name": name, "consent": True, **extra}
        response = self.client.post("/api/v1/auth/register", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    def login(self, email: str) -> dict[str, str]:
        response = self.client.post(
            "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def user(self, email: str, **extra: object) -> dict[str, str]:
        self.register(email, **extra)
        return self.login(email)

    def farm(self, headers: dict[str, str], name: str = "Шабо-Південь") -> dict:
        response = self.client.post(
            "/api/v1/farms", json={"name": name, "region": "Одеська"}, headers=headers
        )
        assert response.status_code == 201, response.text
        return response.json()

    def plot(
        self, headers: dict[str, str], farm_id: str, code: str = "P-01", name: str = "Ділянка 1"
    ) -> dict:
        response = self.client.post(
            f"/api/v1/farms/{farm_id}/plots", json={"code": code, "name": name}, headers=headers
        )
        assert response.status_code == 201, response.text
        return response.json()

    def add_member(self, headers: dict[str, str], farm_id: str, email: str, role: str) -> None:
        response = self.client.post(
            f"/api/v1/farms/{farm_id}/members", json={"email": email, "role": role}, headers=headers
        )
        assert response.status_code == 201, response.text

    def admin(self, email: str = "admin@vineyard.ua") -> dict[str, str]:
        """Register a user, make them a system administrator and log in."""
        self.register(email, name="Адміністратор")
        with SessionLocal() as db:
            db.execute(update(User).where(User.email == email).values(is_system_admin=True))
            db.commit()
        return self.login(email)

    def node(
        self, headers: dict[str, str], farm_id: str, plot_id: str, serial: str = "VN-0001"
    ) -> dict:
        """Register a node on a plot; the response contains the one-time device key."""
        body = {"serial_number": serial, "name": serial, "plot_id": plot_id}
        response = self.client.post(f"/api/v1/farms/{farm_id}/nodes", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    def upload(self, node: dict, readings: list[dict]) -> dict:
        """Send readings as the node itself, in batches of the allowed size."""
        url = f"/api/v1/nodes/{node['node']['id']}/measurements:batch"
        result: dict = {}
        size = get_settings().max_batch_size
        for first in range(0, len(readings), size):
            response = self.client.post(
                url,
                json={"measurements": readings[first : first + size]},
                headers={"X-Device-Key": node["device_key"]},
            )
            assert response.status_code == 200, response.text
            result = response.json()
        return result


@pytest.fixture
def api(client: TestClient) -> Api:
    return Api(client)


@pytest.fixture
def owner(api: Api) -> dict[str, str]:
    """Authorization headers of a farm owner."""
    return api.user("owner@vineyard.ua", name="Олена Власниця")


@pytest.fixture
def farm(api: Api, owner: dict[str, str]) -> dict:
    return api.farm(owner)
