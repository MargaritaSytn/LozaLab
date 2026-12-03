"""Schemas for sensor nodes and measurements."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import MeasurementSource, NodeStatus
from app.schemas.common import AwareDatetime, ORMModel


class Calibration(BaseModel):
    """Two-point calibration of the capacitive soil moisture sensor."""

    soil_adc_dry: int = Field(ge=0, le=4095)
    soil_adc_wet: int = Field(ge=0, le=4095)


class NodeCreate(BaseModel):
    serial_number: str = Field(min_length=4, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    plot_id: uuid.UUID | None = None
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    measurement_interval_min: int = Field(default=15, ge=5, le=240)
    calibration: Calibration | None = None


class NodeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    plot_id: uuid.UUID | None = None
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    status: NodeStatus | None = None
    measurement_interval_min: int | None = Field(default=None, ge=5, le=240)
    calibration: Calibration | None = None


class NodeRead(ORMModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    plot_id: uuid.UUID | None
    serial_number: str
    name: str
    latitude: Decimal | None
    longitude: Decimal | None
    status: NodeStatus
    firmware_version: str | None
    measurement_interval_min: int
    config_version: int
    calibration: dict | None
    last_seen_at: datetime | None
    last_battery_v: Decimal | None
    last_seq_no: int
    created_at: datetime


class NodeCredentials(BaseModel):
    """Returned once on registration or key rotation; the key is never shown again."""

    node: NodeRead
    device_key: str
    qr_payload: str


class NodeConfig(BaseModel):
    """Configuration downloaded by the node firmware during synchronization."""

    node_id: uuid.UUID
    config_version: int
    measurement_interval_min: int
    calibration: dict | None
    server_time: datetime


class MeasurementIn(BaseModel):
    seq_no: int = Field(ge=1, description="Monotonic record number assigned by the node")
    measured_at: AwareDatetime
    soil_moisture_pct: Decimal | None = Field(default=None, ge=0, le=100)
    air_temperature_c: Decimal | None = Field(default=None, ge=-60, le=80)
    air_humidity_pct: Decimal | None = Field(default=None, ge=0, le=100)
    leaf_wetness_pct: Decimal | None = Field(default=None, ge=0, le=100)
    battery_v: Decimal | None = Field(default=None, ge=0, le=5)
    quality_flags: int = Field(default=0, ge=0, le=7)


class MeasurementBatch(BaseModel):
    firmware_version: str | None = Field(default=None, max_length=20)
    measurements: list[MeasurementIn] = Field(min_length=1)


class BatchResult(BaseModel):
    accepted: int
    duplicates: int
    last_seq_no: int = Field(
        description="Highest sequence number stored for the node; the node may drop older records"
    )


class MeasurementRead(BaseModel):
    seq_no: int
    measured_at: datetime
    soil_moisture_pct: float | None
    air_temperature: float | None
    temperature_unit: str
    air_humidity_pct: float | None
    leaf_wetness_pct: float | None
    battery_v: float | None
    quality_flags: int
    source: MeasurementSource
