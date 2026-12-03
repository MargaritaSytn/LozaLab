"""Safe configuration, safe error messages and database limits."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.session import SessionLocal
from app.models import ConditionEvent


def test_jwt_secret_has_no_default(monkeypatch):
    monkeypatch.delenv("VCMS_JWT_SECRET")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_conflict_does_not_reveal_database_details(api, client, owner, farm):
    api.plot(owner, farm["id"])
    response = client.post(
        f"/api/v1/farms/{farm['id']}/plots",
        json={"code": "P-01", "name": "Copy"},
        headers={**owner, "Accept-Language": "en"},
    )
    assert response.status_code == 409
    assert response.json() == {
        "error": {"code": "conflict", "message": "The request conflicts with existing data"}
    }


@pytest.mark.parametrize(("severity", "allowed"), [(0.49, False), (0.5, True), (1, True)])
def test_event_severity_limits(api, owner, farm, severity, allowed):
    plot = api.plot(owner, farm["id"])
    event = ConditionEvent(
        farm_id=farm["id"],
        plot_id=plot["id"],
        started_at=datetime.now(UTC),
        severity=severity,
    )
    with SessionLocal() as db:
        db.add(event)
        if allowed:
            db.flush()
        else:
            with pytest.raises(IntegrityError):
                db.flush()
