"""Fill the database with demo data for manual testing and the video demonstration.

Usage (after ``alembic upgrade head``)::

    python -m scripts.seed_demo

Creates three users (password ``Demo-Vine-2026``), one farm with three plots,
three nodes with two days of readings, two tasks and one inspection.
Running the script twice does nothing if the demo owner already exists.
"""

import math
import random
import uuid
from datetime import timedelta
from decimal import Decimal

from app.core.security import generate_secret_token, hash_password, sha256_hex, utc_now
from app.db.session import SessionLocal
from app.models import (
    Farm,
    FarmMember,
    Inspection,
    InspectionTask,
    Measurement,
    Plot,
    Rule,
    SensorNode,
    TaskStatusHistory,
    User,
)
from app.models.enums import FarmRole, Locale, TaskPriority, TaskStatus
from app.repositories.entities import UserRepository
from app.services.geo import ring_area_ha, ring_centroid
from app.services.settings_service import SettingsService

DEMO_PASSWORD = "Demo-Vine-2026"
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
]

DEMO_CALIBRATION = {
    "soil_adc_dry": 3100,
    "soil_adc_wet": 1250,
    "soil_moisture_dry_pct": 0,
    "soil_moisture_wet_pct": 50,
    "leaf_wet_adc": 2000,
}
DEMO_THRESHOLDS = {"frost_c": 1, "heat_c": 35, "soil_low_pct": 18}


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


def synthetic_reading(hour: float, dryness: float, rng: random.Random) -> dict:
    """Daily temperature cycle with noise; one plot is drier than the others."""
    temperature = 16 + 9 * math.sin((hour - 9) / 24 * 2 * math.pi) + rng.uniform(-0.6, 0.6)
    humidity = max(35.0, min(100.0, 80 - 2.2 * (temperature - 16) + rng.uniform(-3, 3)))
    return {
        "soil_moisture_pct": Decimal(
            f"{max(5.0, 27 - dryness - hour * 0.02 + rng.uniform(-0.4, 0.4)):.2f}"
        ),
        "air_temperature_c": Decimal(f"{temperature:.2f}"),
        "air_humidity_pct": Decimal(f"{humidity:.2f}"),
        "leaf_is_wet": humidity > 92,
    }


def seed() -> None:
    rng = random.Random(2026)
    with SessionLocal() as db:
        if UserRepository(db).get_by_email(USERS[0][0]) is not None:
            print("Demo data already exists.")
            return
        now = utc_now().replace(minute=0, second=0, microsecond=0)
        users = []
        for email, name, _role, locale in USERS:
            user = User(
                email=email,
                password_hash=hash_password(DEMO_PASSWORD),
                full_name=name,
                locale=locale,
                consent_given_at=now,
            )
            db.add(user)
            users.append(user)
        farm = Farm(name="Демо-господарство «Шабо-Південь»", region="Одеська область")
        db.add(farm)
        db.flush()
        for user, (_email, _name, role, _locale) in zip(users, USERS, strict=True):
            db.add(FarmMember(farm_id=farm.id, user_id=user.id, role=role))
        for template in SettingsService(db).current().rule_templates:
            db.add(Rule(farm_id=farm.id, **template.model_dump()))

        keys: dict[str, str] = {}
        plots: list[Plot] = []
        for index, (code, name, variety, lon, lat) in enumerate(PLOTS):
            ring = rectangle(lon, lat)
            c_lat, c_lon = ring_centroid(ring)
            plot = Plot(
                farm_id=farm.id,
                code=code,
                name=name,
                grape_variety=variety,
                planting_year=2008 + index * 4,
                area_ha=Decimal(f"{ring_area_ha(ring):.2f}"),
                contour={"type": "Polygon", "coordinates": [ring]},
                centroid_lat=Decimal(f"{c_lat:.6f}"),
                centroid_lon=Decimal(f"{c_lon:.6f}"),
            )
            db.add(plot)
            db.flush()
            plots.append(plot)

            device_key = generate_secret_token()
            node = SensorNode(
                farm_id=farm.id,
                plot_id=plot.id,
                serial_number=f"VN-{index + 1:04d}",
                name=f"Вузол {code}",
                latitude=plot.centroid_lat,
                longitude=plot.centroid_lon,
                device_key_hash=sha256_hex(device_key),
                key_issued_at=now,
                firmware_version="1.0.0",
                calibration=DEMO_CALIBRATION,
                thresholds=DEMO_THRESHOLDS,
            )
            db.add(node)
            db.flush()
            keys[node.serial_number] = device_key

            dryness = (
                9.0 if code == "SH-03" else 0.0
            )  # SH-03 dries faster: useful for demonstrating rules
            for step in range(48 * 4):  # two days, every 15 minutes
                measured_at = now - timedelta(minutes=15 * (48 * 4 - step))
                hour = step / 4
                db.add(
                    Measurement(
                        node_id=node.id,
                        seq_no=step + 1,
                        measured_at=measured_at,
                        **synthetic_reading(hour, dryness, rng),
                    )
                )
            node.last_seq_no = 48 * 4
            node.last_seen_at = now

        task = InspectionTask(
            farm_id=farm.id,
            plot_id=plots[2].id,
            title="Перевірити вологість ґрунту на SH-03",
            priority_level=TaskPriority.HIGH,
            priority_score=Decimal("48.50"),
            created_by=users[1].id,
            assignee_id=users[2].id,
        )
        db.add(task)
        db.add(
            InspectionTask(
                farm_id=farm.id,
                plot_id=plots[0].id,
                title="Плановий огляд листя",
                priority_level=TaskPriority.LOW,
                priority_score=Decimal("8.00"),
                created_by=users[1].id,
            )
        )
        db.flush()
        db.add(
            TaskStatusHistory(
                task_id=task.id, from_status=None, to_status=TaskStatus.NEW, changed_by=users[1].id
            )
        )
        db.add(
            Inspection(
                client_uuid=uuid.uuid4(),
                farm_id=farm.id,
                plot_id=plots[2].id,
                task_id=task.id,
                author_id=users[2].id,
                observed_at=now - timedelta(hours=3),
                latitude=plots[2].centroid_lat,
                longitude=plots[2].centroid_lon,
                gps_accuracy_m=Decimal("5.0"),
                phenological_stage="BBCH 15",
                notes="Верхній шар ґрунту сухий, листя без видимих змін",
            )
        )
        db.commit()

        print(f"Farm: {farm.id}")
        print(f"Users (password {DEMO_PASSWORD}): " + ", ".join(email for email, *_ in USERS))
        for serial, key in keys.items():
            print(f"Device key {serial}: {key}")


if __name__ == "__main__":
    seed()
