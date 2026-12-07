"""Export and import of farm data and settings (Vision & Scope, IR-17, MF-17).

Three formats, each for its own use:

* JSON — the whole farm (plots, rules, nodes, events, tasks, inspections);
  its ``plots`` and ``rules`` parts can be imported into another farm;
* GeoJSON — plot contours for GIS programs and web maps, and back;
* CSV — raw readings for spreadsheets and statistics packages.
"""

import csv
import io
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import utc_now
from app.models import ConditionEvent, Inspection, InspectionTask, Plot, Rule, SensorNode, User
from app.models.enums import AuditAction, FarmRole
from app.repositories.entities import (
    EventRepository,
    FarmRepository,
    InspectionRepository,
    MeasurementRepository,
    NodeRepository,
    PlotRepository,
    RuleRepository,
    TaskRepository,
)
from app.schemas.exchange import (
    FarmExport,
    FarmImport,
    FarmInfo,
    ImportResult,
    PlotFeature,
    PlotFeatureCollection,
    RuleData,
)
from app.schemas.farms import PlotAttributes, PlotCreate
from app.schemas.nodes import NodeRead
from app.schemas.work import EventRead, InspectionRead, TaskRead
from app.services.access import AccessService
from app.services.analytics_service import resolve_period
from app.services.audit_service import AuditService
from app.services.farm_service import plot_geometry_fields
from app.services.rule_params import rule_params_issue

CSV_COLUMNS = (
    "measured_at_utc",
    "node_serial",
    "plot_code",
    "soil_moisture_pct",
    "air_temperature_c",
    "air_humidity_pct",
    "leaf_is_wet",
    "quality_flags",
)
# Spreadsheet programs recognise UTF-8 (Cyrillic plot codes) only with a byte order mark.
CSV_BOM = "﻿"


def _csv_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _rule_data(rule: Rule, plot_codes: dict[uuid.UUID, str]) -> RuleData:
    return RuleData(
        code=rule.code,
        plot_code=plot_codes.get(rule.plot_id) if rule.plot_id else None,
        name_uk=rule.name_uk,
        name_en=rule.name_en,
        metric=rule.metric,
        params=rule.params,
        weight=rule.weight,
        is_enabled=rule.is_enabled,
    )


class FarmExchangeService:
    """Exports are for agronomists and owners: they move the whole farm at once."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.farms = FarmRepository(db)
        self.plots = PlotRepository(db)
        self.rules = RuleRepository(db)
        self.nodes = NodeRepository(db)
        self.events = EventRepository(db)
        self.tasks = TaskRepository(db)
        self.inspections = InspectionRepository(db)
        self.measurements = MeasurementRepository(db)
        self.access = AccessService(db)
        self.audit = AuditService(db)

    # ── Export ──

    def export_farm(self, user: User, farm_id: uuid.UUID) -> FarmExport:
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        farm = self.farms.get(farm_id)
        plots = self._plots(farm_id)
        plot_codes = {plot.id: plot.code for plot in plots}
        rules = self.rules.list(Rule.farm_id == farm_id, order_by=[Rule.code, Rule.created_at])
        export = FarmExport(
            exported_at=utc_now(),
            farm=FarmInfo(name=farm.name, region=farm.region, timezone=farm.timezone),
            plots=[PlotCreate.model_validate(plot, from_attributes=True) for plot in plots],
            rules=[_rule_data(rule, plot_codes) for rule in rules],
            nodes=[
                NodeRead.model_validate(node)
                for node in self.nodes.list(
                    SensorNode.farm_id == farm_id, order_by=[SensorNode.serial_number]
                )
            ],
            events=[
                EventRead.model_validate(event)
                for event in self.events.list(
                    ConditionEvent.farm_id == farm_id, order_by=[ConditionEvent.id]
                )
            ],
            tasks=[
                TaskRead.model_validate(task)
                for task in self.tasks.list(
                    InspectionTask.farm_id == farm_id, order_by=[InspectionTask.id]
                )
            ],
            inspections=[
                InspectionRead.model_validate(inspection)
                for inspection in self.inspections.list(
                    Inspection.farm_id == farm_id, order_by=[Inspection.id]
                )
            ],
        )
        self._record_export(user, farm_id, "json")
        return export

    def export_plots(self, user: User, farm_id: uuid.UUID) -> PlotFeatureCollection:
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        features = [
            PlotFeature(
                geometry=plot.contour,
                properties=PlotAttributes.model_validate(plot, from_attributes=True),
            )
            for plot in self._plots(farm_id)
        ]
        self._record_export(user, farm_id, "geojson")
        return PlotFeatureCollection(features=features)

    def export_measurements(
        self,
        user: User,
        farm_id: uuid.UUID,
        time_from: datetime | None,
        time_to: datetime | None,
    ) -> str:
        """Readings in metric units and UTC, exactly as stored (no unit conversion)."""
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        start, end = resolve_period(time_from, time_to)
        buffer = io.StringIO()
        buffer.write(CSV_BOM)
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        for reading, serial, plot_code in self.measurements.for_farm(farm_id, start, end):
            row = (
                reading.measured_at,
                serial,
                plot_code,
                reading.soil_moisture_pct,
                reading.air_temperature_c,
                reading.air_humidity_pct,
                reading.leaf_is_wet,
                reading.quality_flags,
            )
            writer.writerow([_csv_value(value) for value in row])
        self._record_export(user, farm_id, "csv")
        return buffer.getvalue()

    def _plots(self, farm_id: uuid.UUID) -> list[Plot]:
        return self.plots.list(Plot.farm_id == farm_id, order_by=[Plot.code])

    def _record_export(self, user: User, farm_id: uuid.UUID, file_format: str) -> None:
        # Bulk exports are recorded: they are the easiest way to take a farm's data away.
        self.audit.record(AuditAction.FARM_EXPORTED, user.id, "farm", farm_id, format=file_format)
        self.db.commit()

    # ── Import ──

    def import_farm(self, user: User, farm_id: uuid.UUID, data: FarmImport) -> ImportResult:
        """Create or update plots by code and rules by code and plot, in one transaction."""
        self.access.require(user, farm_id, FarmRole.AGRONOMIST)
        result = ImportResult(plots_created=0, plots_updated=0, rules_created=0, rules_updated=0)
        plots = {plot.code: plot for plot in self._plots(farm_id)}
        for item in data.plots:
            values = item.model_dump()
            values.update(plot_geometry_fields(values["contour"], item.area_ha))
            if item.code in plots:
                self.plots.update(plots[item.code], values)
                result.plots_updated += 1
            else:
                plots[item.code] = self.plots.add(Plot(farm_id=farm_id, **values))
                result.plots_created += 1
        for rule in data.rules:
            created = self._import_rule(farm_id, rule, plots)
            result.rules_created += created
            result.rules_updated += not created
        self.audit.record(
            AuditAction.FARM_IMPORTED, user.id, "farm", farm_id, **result.model_dump()
        )
        self.db.commit()
        return result

    def import_plots(
        self, user: User, farm_id: uuid.UUID, collection: PlotFeatureCollection
    ) -> ImportResult:
        plots = [
            PlotCreate(**feature.properties.model_dump(), contour=feature.geometry)
            for feature in collection.features
        ]
        return self.import_farm(user, farm_id, FarmImport(plots=plots))

    def _import_rule(self, farm_id: uuid.UUID, data: RuleData, plots: dict[str, Plot]) -> bool:
        """Apply one rule; True when it was created."""
        field = rule_params_issue(data.code, data.params)
        if field is not None:
            raise AppError("rule_params_invalid", 422, rule=data.code, field=field)
        plot_id = None
        if data.plot_code is not None:
            if data.plot_code not in plots:
                raise AppError("import_unknown_plot", 422, plot=data.plot_code)
            plot_id = plots[data.plot_code].id
        values: dict[str, Any] = data.model_dump(exclude={"plot_code"})
        rule = self.rules.find(farm_id, data.code, plot_id)
        if rule is not None:
            self.rules.update(rule, values)
            return False
        self.rules.add(Rule(farm_id=farm_id, plot_id=plot_id, **values))
        return True
