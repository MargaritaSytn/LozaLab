"""Use cases for sensor nodes and measurement ingestion."""

import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, AuthError, ConflictError, NotFoundError
from app.core.security import generate_secret_token, secrets_equal, sha256_hex, utc_now
from app.core.units import temperature_for, temperature_unit
from app.models import Measurement, SensorNode, User
from app.models.enums import AuditAction, FarmRole, NodeStatus
from app.repositories.entities import MeasurementRepository, NodeRepository, PlotRepository
from app.schemas.nodes import (
    BatchResult,
    MeasurementBatch,
    MeasurementRead,
    NodeCreate,
    NodeState,
    NodeUpdate,
    PlotState,
)
from app.services.access import AccessService
from app.services.audit_service import AuditService
from app.services.measurement_quality import flag_out_of_range

# Changing any of these fields means the node must download a new configuration.
CONFIG_FIELDS = {"measurement_interval_s", "calibration", "thresholds"}


def qr_payload_for(node: SensorNode) -> str:
    """Text encoded in the QR label of a node (no secrets inside)."""
    return f"VCMS:NODE:{node.serial_number}:{node.id}"


class NodeService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.nodes = NodeRepository(db)
        self.plots = PlotRepository(db)
        self.access = AccessService(db)
        self.audit = AuditService(db)

    def list_nodes(
        self, user: User, farm_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[SensorNode], int]:
        self.access.require(user, farm_id, FarmRole.VIEWER)
        condition = SensorNode.farm_id == farm_id
        items = self.nodes.list(
            condition, order_by=[SensorNode.serial_number], limit=limit, offset=offset
        )
        return items, self.nodes.count(condition)

    def get_node(self, user: User, node_id: uuid.UUID) -> SensorNode:
        node = self._load(node_id)
        self.access.require(user, node.farm_id, FarmRole.VIEWER)
        return node

    def register_node(
        self, user: User, farm_id: uuid.UUID, data: NodeCreate
    ) -> tuple[SensorNode, str]:
        """Register a node and issue its device key. The plain key is returned only once."""
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        if self.nodes.get_by_serial(data.serial_number) is not None:
            raise ConflictError("conflict")
        self._check_plot(farm_id, data.plot_id)
        device_key = generate_secret_token()
        values = data.model_dump()
        node = self.nodes.add(
            SensorNode(
                farm_id=farm_id,
                device_key_hash=sha256_hex(device_key),
                key_issued_at=utc_now(),
                **values,
            )
        )
        self.db.commit()
        return node, device_key

    def update_node(self, user: User, node_id: uuid.UUID, data: NodeUpdate) -> SensorNode:
        node = self._load(node_id)
        self.access.require(user, node.farm_id, FarmRole.AGRONOMIST)
        changes = data.model_dump(exclude_unset=True)
        if "plot_id" in changes:
            self._check_plot(node.farm_id, changes["plot_id"])
        if CONFIG_FIELDS & changes.keys():
            changes["config_version"] = node.config_version + 1
        self.nodes.update(node, changes)
        self.db.commit()
        return node

    def rotate_key(self, user: User, node_id: uuid.UUID) -> tuple[SensorNode, str]:
        """Issue a new device key; the old key stops working immediately."""
        node = self._load(node_id)
        self.access.require(user, node.farm_id, FarmRole.AGRONOMIST)
        device_key = generate_secret_token()
        node.device_key_hash = sha256_hex(device_key)
        node.key_issued_at = utc_now()
        self.audit.record(AuditAction.NODE_KEY_ROTATED, user.id, "node", node.id)
        self.db.commit()
        return node, device_key

    def revoke_key(self, user: User, node_id: uuid.UUID) -> SensorNode:
        """Disable a lost or stolen node at once; it works again only after a new key is issued."""
        node = self._load(node_id)
        self.access.require(user, node.farm_id, FarmRole.AGRONOMIST)
        node.device_key_hash = None
        node.key_issued_at = None
        self.audit.record(AuditAction.NODE_KEY_REVOKED, user.id, "node", node.id)
        self.db.commit()
        return node

    def delete_node(self, user: User, node_id: uuid.UUID) -> None:
        node = self._load(node_id)
        self.access.require(user, node.farm_id, FarmRole.AGRONOMIST)
        self.nodes.delete(node)
        self.db.commit()

    def authenticate_device(self, node_id: uuid.UUID, device_key: str) -> SensorNode:
        """Authenticate a node by its key (constant-time hash comparison)."""
        node = self.nodes.get(node_id)
        if node is None or not secrets_equal(device_key, node.device_key_hash):
            raise AuthError("device_key_invalid")
        return node

    def _load(self, node_id: uuid.UUID) -> SensorNode:
        node = self.nodes.get(node_id)
        if node is None:
            raise NotFoundError("node")
        return node

    def _check_plot(self, farm_id: uuid.UUID, plot_id: uuid.UUID | None) -> None:
        if plot_id is None:
            return
        plot = self.plots.get(plot_id)
        if plot is None:
            raise NotFoundError("plot")
        if plot.farm_id != farm_id:
            raise AppError("plot_other_farm", status_code=422)


class MeasurementService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.measurements = MeasurementRepository(db)
        self.nodes = NodeRepository(db)
        self.plots = PlotRepository(db)
        self.access = AccessService(db)

    def ingest_batch(self, node: SensorNode, batch: MeasurementBatch) -> BatchResult:
        """Store a batch of readings idempotently and update the node's state.

        The node deletes records from its buffer only after it receives
        ``last_seq_no``, so a lost response never leads to data loss, and a
        repeated batch never leads to duplicates.
        """
        max_size = get_settings().max_batch_size
        if len(batch.measurements) > max_size:
            raise AppError("batch_too_large", status_code=413, max=max_size)
        if node.status == NodeStatus.RETIRED:
            raise AppError("node_retired", status_code=409)

        rows = [
            {**flag_out_of_range(reading.model_dump()), "node_id": node.id}
            for reading in sorted(batch.measurements, key=lambda item: item.seq_no)
        ]
        inserted = self.measurements.insert_ignoring_duplicates(rows)

        newest = rows[-1]
        node.last_seen_at = utc_now()
        node.last_seq_no = max(node.last_seq_no, newest["seq_no"])
        if batch.firmware_version:
            node.firmware_version = batch.firmware_version
        if node.status == NodeStatus.INACTIVE:
            node.status = NodeStatus.ACTIVE
        self.db.commit()
        return BatchResult(
            accepted=len(inserted),
            duplicates=len(rows) - len(inserted),
            last_seq_no=node.last_seq_no,
        )

    def list_for_user(
        self,
        user: User,
        node: SensorNode,
        time_from: datetime | None,
        time_to: datetime | None,
        limit: int,
        offset: int,
    ) -> list[MeasurementRead]:
        """Readings of a node, converted to the user's preferred unit system."""
        self.access.require(user, node.farm_id, FarmRole.VIEWER)
        query = (
            self.measurements.query_for_node(node.id, time_from, time_to)
            .limit(limit)
            .offset(offset)
        )
        unit = temperature_unit(user.unit_system)
        return [self._to_read(row, user, unit) for row in self.db.scalars(query)]

    def plot_state(self, user: User, plot_id: uuid.UUID) -> PlotState:
        """Latest reading of each node on a plot, in the user's unit system."""
        plot = self.plots.get(plot_id)
        if plot is None:
            raise NotFoundError("plot")
        self.access.require(user, plot.farm_id, FarmRole.VIEWER)
        nodes = self.nodes.list(
            SensorNode.plot_id == plot_id,
            SensorNode.status != NodeStatus.RETIRED,
            order_by=[SensorNode.serial_number],
        )
        latest = self.measurements.latest_by_node([node.id for node in nodes])
        unit = temperature_unit(user.unit_system)
        states = []
        for node in nodes:
            reading = latest.get(node.id)
            states.append(
                NodeState(
                    node_id=node.id,
                    name=node.name,
                    is_online=node.is_online,
                    last_seen_at=node.last_seen_at,
                    latest=self._to_read(reading, user, unit) if reading else None,
                )
            )
        return PlotState(plot_id=plot_id, nodes=states)

    @staticmethod
    def _to_read(row: Measurement, user: User, unit: str) -> MeasurementRead:
        def as_float(value: object) -> float | None:
            return None if value is None else float(value)

        return MeasurementRead(
            seq_no=row.seq_no,
            measured_at=row.measured_at,
            soil_moisture_pct=as_float(row.soil_moisture_pct),
            air_temperature=temperature_for(row.air_temperature_c, user.unit_system),
            temperature_unit=unit,
            air_humidity_pct=as_float(row.air_humidity_pct),
            leaf_is_wet=row.leaf_is_wet,
            quality_flags=row.quality_flags,
        )
