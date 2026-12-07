"""Fill the database with demo data that shows the business logic at work.

Usage (after ``alembic upgrade head``)::

    python -m scripts.seed_demo

Creates a system administrator and three farm users (password ``Demo-Vine-2026``),
one farm with five plots and a node on each, two days of readings and the same
weeks of three previous seasons. Three plots get a scenario that the rules must
notice:

* SH-02 dries out during the last 10 hours (R-01, R-06, R-07, R-08);
* SH-04 has wet leaves on a mild humid night (R-05);
* the air temperature sensor of SH-05 freezes for 8 hours (R-09).

Then the processing chain runs once, so events, prioritized tasks and
notifications exist, and the agronomist requests a summary of the last day.
Running the script twice does nothing if the demo owner already exists.
"""

import math
import random
import uuid
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import batched

from sqlalchemy.orm import Session

from app.core.security import generate_secret_token, hash_password, sha256_hex, utc_now
from app.db.session import SessionLocal
from app.models import (
    Farm,
    FarmMember,
    Inspection,
    InspectionTask,
    Plot,
    Rule,
    SensorNode,
    User,
)
from app.models.enums import FarmRole, Locale, TaskPriority
from app.repositories.entities import MeasurementRepository, UserRepository
from app.schemas.work import SummaryRequest
from app.services.aggregation_service import AggregationService
from app.services.geo import ring_area_ha, ring_centroid
from app.services.processing_service import FarmProcessingReport, ProcessingService
from app.services.settings_service import SettingsService
from app.services.summary_service import SummaryService

DEMO_PASSWORD = "Demo-Vine-2026"
ADMIN = ("admin@demo.vineyard.ua", "Марія Адміністратор")
USERS = [
    ("owner@demo.vineyard.ua", "Олена Коваль", FarmRole.OWNER, Locale.UK),
    ("agronomist@demo.vineyard.ua", "Андрій Мельник", FarmRole.AGRONOMIST, Locale.UK),
    ("inspector@demo.vineyard.ua", "Ivan Bondar", FarmRole.INSPECTOR, Locale.EN),
]
# (code, name, variety, south-west corner lon/lat) — small rectangles near Shabo, Odesa region.
PLOTS = [
    ("SH-01", "Шабо Північна", "Telti-Kuruk", 30.3800, 46.1300),
    ("SH-02", "Ґрунтова біля лиману", "Cabernet Sauvignon", 30.3830, 46.1300),
    ("SH-03", "Ізмаїльський схил", "Rkatsiteli", 30.3860, 46.1290),
    ("SH-04", "Низина біля ставка", "Sauvignon Blanc", 30.3800, 46.1325),
    ("SH-05", "Верхня тераса", "Merlot", 30.3840, 46.1325),
]

DEMO_CALIBRATION = {
    "soil_adc_dry": 3100,
    "soil_adc_wet": 1250,
    "soil_moisture_dry_pct": 0,
    "soil_moisture_wet_pct": 50,
    "leaf_wet_adc": 2000,
}
DEMO_THRESHOLDS = {"frost_c": 1, "heat_c": 35, "soil_low_pct": 18}

READINGS_PER_HOUR = 4
READING_STEP = timedelta(minutes=15)
CURRENT_HOURS = 48
HISTORY_SEASONS = 3
SOIL_LEVEL_PCT = 27.0
# Seasons differ (rainy and dry years), which gives the seasonal norm a realistic spread.
SEASON_SOIL_SHIFTS_PP = (-3.0, 2.0, 1.0)
# The same ISO week of a previous season lies a whole number of weeks back.
SEASON_SHIFT = timedelta(weeks=52)
HISTORY_HALF_WINDOW = timedelta(days=7)
INSERT_CHUNK = 1000

Reading = dict[str, object]


def rectangle(
    lon: float, lat: float, width: float = 0.0026, height: float = 0.0018
) -> list[list[float]]:
    return [
        [lon, lat],
        [lon + width, lat],
        [lon + width, lat + height],
        [lon, lat + height],
        [lon, lat],
    ]


def synthetic_reading(moment: datetime, soil_level: float, rng: random.Random) -> Reading:
    """Daily temperature cycle with noise; humidity falls as the air warms up."""
    hour = moment.hour + moment.minute / 60
    temperature = 16 + 9 * math.sin((hour - 9) / 24 * 2 * math.pi) + rng.uniform(-0.6, 0.6)
    humidity = max(35.0, min(100.0, 80 - 2.2 * (temperature - 16) + rng.uniform(-3, 3)))
    return {
        "soil_moisture_pct": Decimal(f"{soil_level + rng.uniform(-0.8, 0.8):.2f}"),
        "air_temperature_c": Decimal(f"{temperature:.2f}"),
        "air_humidity_pct": Decimal(f"{humidity:.2f}"),
        "leaf_is_wet": humidity > 92,
    }


# ── Scenarios: change the readings of the last hours of one plot ──


def dry_spell(reading: Reading, rng: random.Random) -> None:
    reading["soil_moisture_pct"] = Decimal(f"{13.5 + rng.uniform(-0.4, 0.4):.2f}")


def wet_night(reading: Reading, rng: random.Random) -> None:
    reading["leaf_is_wet"] = True
    reading["air_temperature_c"] = Decimal(f"{15 + rng.uniform(-0.5, 0.5):.2f}")
    reading["air_humidity_pct"] = Decimal(f"{94 + rng.uniform(-1.5, 1.5):.2f}")


def frozen_sensor(reading: Reading, _rng: random.Random) -> None:
    reading["air_temperature_c"] = Decimal("18.40")


Scenario = Callable[[Reading, random.Random], None]
SCENARIOS: dict[str, tuple[Scenario, int]] = {
    "SH-02": (dry_spell, 10),
    "SH-04": (wet_night, 9),
    "SH-05": (frozen_sensor, 8),
}


def moments(start: datetime, end: datetime) -> Iterator[datetime]:
    moment = start
    while moment < end:
        yield moment
        moment += READING_STEP


def history_windows(now: datetime) -> list[tuple[datetime, datetime]]:
    """Two weeks around today's date in each of the previous seasons, oldest first."""
    centres = [now - SEASON_SHIFT * season for season in range(HISTORY_SEASONS, 0, -1)]
    return [(centre - HISTORY_HALF_WINDOW, centre + HISTORY_HALF_WINDOW) for centre in centres]


def reading_plan(now: datetime) -> list[tuple[datetime, float]]:
    """Moments of all readings with the soil moisture level of their season."""
    plan = [
        (moment, SOIL_LEVEL_PCT + shift)
        for (start, end), shift in zip(history_windows(now), SEASON_SOIL_SHIFTS_PP, strict=True)
        for moment in moments(start, end)
    ]
    plan += [
        (moment, SOIL_LEVEL_PCT) for moment in moments(now - timedelta(hours=CURRENT_HOURS), now)
    ]
    return plan


class DemoSeeder:
    def __init__(self, db: Session, now: datetime) -> None:
        self.db = db
        self.now = now
        self.rng = random.Random(2026)
        self.measurements = MeasurementRepository(db)

    def seed(self) -> None:
        self._admin()
        users = self._farm_users()
        farm = self._farm(users)
        keys: dict[str, str] = {}
        plots: dict[str, Plot] = {}
        for index, plot_row in enumerate(PLOTS):
            plot = plots[plot_row[0]] = self._plot(farm, index, plot_row)
            node, keys[f"VN-{index + 1:04d}"] = self._node(farm, plot, index)
            self._readings(node, plot.code)
        self._work(farm, plots, users)
        self.db.commit()

        for start, end in history_windows(self.now):
            AggregationService(self.db).aggregate_farm(farm.id, start, end)
        reports = ProcessingService(self.db).run_all(self.now)
        summary = SummaryService(self.db).request_summary(
            users[1], farm.id, SummaryRequest(period_end=self.now), "uk"
        )
        self._print(farm, keys, reports[0], summary.status)

    def _admin(self) -> None:
        email, name = ADMIN
        self.db.add(self._user(email, name, Locale.UK, is_system_admin=True))

    def _farm_users(self) -> list[User]:
        users = [self._user(email, name, locale) for email, name, _role, locale in USERS]
        self.db.add_all(users)
        return users

    def _user(self, email: str, name: str, locale: Locale, is_system_admin: bool = False) -> User:
        return User(
            email=email,
            password_hash=hash_password(DEMO_PASSWORD),
            full_name=name,
            locale=locale,
            is_system_admin=is_system_admin,
            consent_given_at=self.now,
        )

    def _farm(self, users: list[User]) -> Farm:
        farm = Farm(name="Демо-господарство «Шабо-Південь»", region="Одеська область")
        self.db.add(farm)
        self.db.flush()
        for user, (_email, _name, role, _locale) in zip(users, USERS, strict=True):
            self.db.add(FarmMember(farm_id=farm.id, user_id=user.id, role=role))
        for template in SettingsService(self.db).current().rule_templates:
            self.db.add(Rule(farm_id=farm.id, **template.model_dump()))
        return farm

    def _plot(self, farm: Farm, index: int, row: tuple[str, str, str, float, float]) -> Plot:
        code, name, variety, lon, lat = row
        ring = rectangle(lon, lat)
        c_lat, c_lon = ring_centroid(ring)
        plot = Plot(
            farm_id=farm.id,
            code=code,
            name=name,
            grape_variety=variety,
            planting_year=2008 + index * 3,
            area_ha=Decimal(f"{ring_area_ha(ring):.2f}"),
            contour={"type": "Polygon", "coordinates": [ring]},
            centroid_lat=Decimal(f"{c_lat:.6f}"),
            centroid_lon=Decimal(f"{c_lon:.6f}"),
        )
        self.db.add(plot)
        self.db.flush()
        return plot

    def _node(self, farm: Farm, plot: Plot, index: int) -> tuple[SensorNode, str]:
        device_key = generate_secret_token()
        node = SensorNode(
            farm_id=farm.id,
            plot_id=plot.id,
            serial_number=f"VN-{index + 1:04d}",
            name=f"Вузол {plot.code}",
            latitude=plot.centroid_lat,
            longitude=plot.centroid_lon,
            device_key_hash=sha256_hex(device_key),
            key_issued_at=self.now,
            firmware_version="1.0.0",
            calibration=DEMO_CALIBRATION,
            thresholds=DEMO_THRESHOLDS,
        )
        self.db.add(node)
        self.db.flush()
        return node, device_key

    def _readings(self, node: SensorNode, plot_code: str) -> None:
        """Previous seasons first, then the last two days with the plot's scenario."""
        plan = reading_plan(self.now)
        scenario, hours = SCENARIOS.get(plot_code, (None, 0))
        scenario_start = self.now - timedelta(hours=hours)
        rows = []
        for seq_no, (moment, soil_level) in enumerate(plan, start=1):
            reading = synthetic_reading(moment, soil_level, self.rng)
            if scenario is not None and moment >= scenario_start:
                scenario(reading, self.rng)
            rows.append({"node_id": node.id, "seq_no": seq_no, "measured_at": moment, **reading})
        for chunk in batched(rows, INSERT_CHUNK):
            self.measurements.insert_ignoring_duplicates(chunk)
        node.last_seq_no = len(rows)
        node.last_seen_at = plan[-1][0]

    def _work(self, farm: Farm, plots: dict[str, Plot], users: list[User]) -> None:
        """A planned manual task and an earlier inspection, as an agronomist would leave them."""
        self.db.add(
            InspectionTask(
                farm_id=farm.id,
                plot_id=plots["SH-01"].id,
                title="Плановий огляд листя",
                priority_level=TaskPriority.LOW,
                priority_score=Decimal("8.00"),
                created_by=users[1].id,
            )
        )
        self.db.add(
            Inspection(
                client_uuid=uuid.uuid4(),
                farm_id=farm.id,
                plot_id=plots["SH-03"].id,
                author_id=users[2].id,
                observed_at=self.now - timedelta(hours=30),
                latitude=plots["SH-03"].centroid_lat,
                longitude=plots["SH-03"].centroid_lon,
                gps_accuracy_m=Decimal("5.0"),
                phenological_stage="BBCH 15",
                notes="Верхній шар ґрунту вологий, листя без видимих змін",
            )
        )

    @staticmethod
    def _print(
        farm: Farm, keys: dict[str, str], report: FarmProcessingReport, summary_status: str
    ) -> None:
        print(f"Farm: {farm.id}")
        emails = [ADMIN[0], *(email for email, *_ in USERS)]
        print(f"Users (password {DEMO_PASSWORD}): " + ", ".join(emails))
        for serial, key in keys.items():
            print(f"Device key {serial}: {key}")
        print(f"Processing: {report}")
        print(f"Summary: {summary_status}")


def seed() -> None:
    with SessionLocal() as db:
        if UserRepository(db).get_by_email(USERS[0][0]) is not None:
            print("Demo data already exists.")
            return
        DemoSeeder(db, utc_now().replace(minute=0, second=0, microsecond=0)).seed()


if __name__ == "__main__":
    seed()
