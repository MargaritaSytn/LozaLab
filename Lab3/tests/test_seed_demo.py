"""The demo data really show the business logic: each scenario fires its rules."""

from collections import defaultdict

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import ConditionEvent, InspectionTask, Notification, Plot, Rule, Summary, User
from scripts import seed_demo


def fired_rules() -> dict[str, set[str]]:
    query = (
        select(Plot.code, Rule.code)
        .join(ConditionEvent, ConditionEvent.plot_id == Plot.id)
        .join(Rule, Rule.id == ConditionEvent.rule_id)
    )
    with SessionLocal() as db:
        by_plot: dict[str, set[str]] = defaultdict(set)
        for plot_code, rule_code in db.execute(query):
            by_plot[plot_code].add(rule_code)
        return dict(by_plot)


def test_scenarios_fire_their_rules(capsys):
    seed_demo.seed()
    fired = fired_rules()
    assert {"R-01", "R-06", "R-08"} <= fired["SH-02"]  # the dry spell
    assert "R-05" in fired["SH-04"]  # the wet night
    assert "R-09" in fired["SH-05"]  # the frozen temperature sensor
    assert "SH-01" not in fired and "SH-03" not in fired  # quiet plots stay quiet

    with SessionLocal() as db:
        tasks = db.scalars(select(InspectionTask).where(InspectionTask.source == "rule")).all()
        assert len(tasks) == 3 and all(task.priority_breakdown for task in tasks)
        assert db.scalar(select(Notification.id).limit(1)) is not None
        assert db.scalar(select(Summary.status)) == "ready"
        admin = db.scalar(select(User).where(User.email == seed_demo.ADMIN[0]))
        assert admin.is_system_admin
    assert "Device key VN-0005" in capsys.readouterr().out


def test_second_run_does_nothing(capsys):
    seed_demo.seed()
    seed_demo.seed()
    assert capsys.readouterr().out.endswith("Demo data already exists.\n")
