"""Sensor node and measurement endpoints (used by users and by the IoT client)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.api.deps import CurrentUser, DbSession, Page, set_total
from app.core.errors import AuthError
from app.core.security import utc_now
from app.models import SensorNode
from app.schemas.common import ERROR_RESPONSES, AwareDatetime
from app.schemas.nodes import (
    BatchResult,
    MeasurementBatch,
    MeasurementRead,
    NodeConfig,
    NodeCreate,
    NodeCredentials,
    NodeRead,
    NodeUpdate,
    PlotState,
)
from app.services.node_service import MeasurementService, NodeService, qr_payload_for

router = APIRouter(responses=ERROR_RESPONSES)
DeviceKey = Annotated[
    str | None, Header(alias="X-Device-Key", description="Secret key of the sensor node")
]


def _authenticated_node(
    node_id: uuid.UUID, db: DbSession, device_key: DeviceKey = None
) -> SensorNode:
    """Resolve the calling node from its path id and the ``X-Device-Key`` header."""
    if not device_key:
        raise AuthError("device_key_invalid")
    return NodeService(db).authenticate_device(node_id, device_key)


CurrentNode = Annotated[SensorNode, Depends(_authenticated_node)]


def _credentials(node: SensorNode, device_key: str) -> NodeCredentials:
    return NodeCredentials(
        node=NodeRead.model_validate(node), device_key=device_key, qr_payload=qr_payload_for(node)
    )


@router.get("/farms/{farm_id}/nodes", response_model=list[NodeRead], tags=["nodes"])
def list_nodes(
    farm_id: uuid.UUID, user: CurrentUser, db: DbSession, page: Page, response: Response
) -> list[NodeRead]:
    items, total = NodeService(db).list_nodes(user, farm_id, page.limit, page.offset)
    set_total(response, total)
    return [NodeRead.model_validate(node) for node in items]


@router.post(
    "/farms/{farm_id}/nodes",
    response_model=NodeCredentials,
    status_code=status.HTTP_201_CREATED,
    tags=["nodes"],
    summary="Register a node; the device key is returned only in this response",
)
def register_node(
    farm_id: uuid.UUID, data: NodeCreate, user: CurrentUser, db: DbSession
) -> NodeCredentials:
    return _credentials(*NodeService(db).register_node(user, farm_id, data))


@router.get("/nodes/{node_id}", response_model=NodeRead, tags=["nodes"])
def get_node(node_id: uuid.UUID, user: CurrentUser, db: DbSession) -> NodeRead:
    return NodeRead.model_validate(NodeService(db).get_node(user, node_id))


@router.patch(
    "/nodes/{node_id}",
    response_model=NodeRead,
    tags=["nodes"],
    summary="Update a node; interval, calibration or threshold changes increase config_version",
)
def update_node(node_id: uuid.UUID, data: NodeUpdate, user: CurrentUser, db: DbSession) -> NodeRead:
    return NodeRead.model_validate(NodeService(db).update_node(user, node_id, data))


@router.delete("/nodes/{node_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["nodes"])
def delete_node(node_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    NodeService(db).delete_node(user, node_id)


@router.post(
    "/nodes/{node_id}/revoke-key",
    response_model=NodeRead,
    tags=["nodes"],
    summary="Revoke the device key; the node is refused until a new key is issued",
)
def revoke_key(node_id: uuid.UUID, user: CurrentUser, db: DbSession) -> NodeRead:
    return NodeRead.model_validate(NodeService(db).revoke_key(user, node_id))


@router.post(
    "/nodes/{node_id}/rotate-key",
    response_model=NodeCredentials,
    tags=["nodes"],
    summary="Issue a new device key and revoke the old one",
)
def rotate_key(node_id: uuid.UUID, user: CurrentUser, db: DbSession) -> NodeCredentials:
    return _credentials(*NodeService(db).rotate_key(user, node_id))


@router.get(
    "/nodes/{node_id}/config",
    response_model=NodeConfig,
    tags=["device"],
    summary="Configuration for the node firmware (device key authentication)",
)
def get_node_config(node: CurrentNode) -> NodeConfig:
    return NodeConfig(
        node_id=node.id,
        config_version=node.config_version,
        measurement_interval_s=node.measurement_interval_s,
        calibration=node.calibration,
        thresholds=node.thresholds,
        server_time=utc_now(),
    )


@router.post(
    "/nodes/{node_id}/measurements:batch",
    response_model=BatchResult,
    tags=["device"],
    summary="Upload buffered readings of the node (device key authentication)",
)
def upload_batch(batch: MeasurementBatch, node: CurrentNode, db: DbSession) -> BatchResult:
    return MeasurementService(db).ingest_batch(node, batch)


@router.get(
    "/nodes/{node_id}/measurements",
    response_model=list[MeasurementRead],
    tags=["measurements"],
    summary="Readings of a node (newest first) in the user's unit system",
)
def list_measurements(
    node_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    page: Page,
    time_from: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    time_to: Annotated[AwareDatetime | None, Query(alias="to")] = None,
) -> list[MeasurementRead]:
    node = NodeService(db).get_node(user, node_id)
    return MeasurementService(db).list_for_user(
        user, node, time_from, time_to, page.limit, page.offset
    )


@router.get(
    "/plots/{plot_id}/state",
    response_model=PlotState,
    tags=["plots"],
    summary="Latest readings and connection state of the nodes on a plot",
)
def get_plot_state(plot_id: uuid.UUID, user: CurrentUser, db: DbSession) -> PlotState:
    return MeasurementService(db).plot_state(user, plot_id)
