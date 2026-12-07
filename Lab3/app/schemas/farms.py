"""Schemas for farms, members and plots."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import FarmRole
from app.schemas.common import ORMModel, TimeZoneName


class FarmCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    region: str | None = Field(default=None, max_length=100)
    country_code: str = Field(default="UA", pattern=r"^[A-Z]{2}$")
    timezone: TimeZoneName = "Europe/Kyiv"
    description: str | None = Field(default=None, max_length=2000)


class FarmUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    region: str | None = Field(default=None, max_length=100)
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    timezone: TimeZoneName | None = None
    description: str | None = Field(default=None, max_length=2000)


class FarmRead(ORMModel):
    id: uuid.UUID
    name: str
    region: str | None
    country_code: str
    timezone: str
    description: str | None
    created_at: datetime
    my_role: FarmRole | None = None


class MemberAdd(BaseModel):
    email: EmailStr
    role: FarmRole


class MemberUpdate(BaseModel):
    role: FarmRole


class MemberRead(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: FarmRole
    joined_at: datetime


class GeoJsonPolygon(BaseModel):
    """GeoJSON Polygon in WGS 84: ``coordinates`` is a list of linear rings of [lon, lat]."""

    type: Literal["Polygon"]
    coordinates: list[list[tuple[float, float]]] = Field(min_length=1)

    @field_validator("coordinates")
    @classmethod
    def check_rings(cls, rings: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
        for ring in rings:
            if len(ring) < 4:
                raise ValueError("A linear ring needs at least 4 positions")
            if ring[0] != ring[-1]:
                raise ValueError("A linear ring must be closed (first position == last position)")
            for lon, lat in ring:
                if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    raise ValueError(f"Position out of range: [{lon}, {lat}]")
        return rings


class PlotAttributes(BaseModel):
    """Everything about a plot except its contour (the ``properties`` of a GeoJSON feature)."""

    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=150)
    grape_variety: str | None = Field(default=None, max_length=100)
    planting_year: int | None = Field(default=None, ge=1900, le=2100)
    area_ha: Decimal | None = Field(default=None, gt=0, max_digits=8, decimal_places=2)
    importance_factor: Decimal = Field(
        default=Decimal("1.00"), ge=Decimal("0.8"), le=Decimal("1.2")
    )


class PlotCreate(PlotAttributes):
    contour: GeoJsonPolygon | None = None


class PlotUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    grape_variety: str | None = Field(default=None, max_length=100)
    planting_year: int | None = Field(default=None, ge=1900, le=2100)
    area_ha: Decimal | None = Field(default=None, gt=0, max_digits=8, decimal_places=2)
    importance_factor: Decimal | None = Field(default=None, ge=Decimal("0.8"), le=Decimal("1.2"))
    contour: GeoJsonPolygon | None = None


class PlotRead(ORMModel):
    id: uuid.UUID
    farm_id: uuid.UUID
    code: str
    name: str
    grape_variety: str | None
    planting_year: int | None
    area_ha: Decimal | None
    area_acres: float | None = None
    importance_factor: Decimal
    contour: dict | None
    centroid_lat: Decimal | None
    centroid_lon: Decimal | None
    created_at: datetime
    updated_at: datetime
