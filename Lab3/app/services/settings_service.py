"""System settings changed by administrators at run time (IR-15).

Services read the settings at the start of every operation, so a change
takes effect on the next request or the next pass of the worker without
restarting anything.
"""

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import SystemSetting, User
from app.models.enums import AuditAction
from app.models.settings import SETTINGS_ROW_ID
from app.repositories.entities import SystemSettingRepository
from app.schemas.admin import RuleTemplate, SystemSettingsRead, SystemSettingsValues
from app.services.audit_service import AuditService
from app.services.default_rules import DEFAULT_RULES
from app.services.rule_params import PARAMS_BY_CODE


def default_settings() -> SystemSettingsValues:
    """Values used until an administrator saves the settings for the first time."""
    return SystemSettingsValues(rule_templates=[RuleTemplate(**rule) for rule in DEFAULT_RULES])


def check_rule_templates(templates: list[RuleTemplate]) -> None:
    """Reject templates the rule engine could not evaluate.

    A broken rule in a farm is only skipped, but a broken template would be
    copied into every new farm, so it is refused before it is saved.
    """
    for template in templates:
        params_model = PARAMS_BY_CODE.get(template.code)
        if params_model is None:
            raise AppError("rule_template_invalid", 422, rule=template.code, field="code")
        try:
            params_model.model_validate(template.params)
        except ValidationError as error:
            field = ".".join(str(part) for part in error.errors()[0]["loc"])
            raise AppError("rule_template_invalid", 422, rule=template.code, field=field) from error


def changed_fields(before: SystemSettingsValues, after: SystemSettingsValues) -> list[str]:
    return [
        name
        for name in SystemSettingsValues.model_fields
        if getattr(before, name) != getattr(after, name)
    ]


class SettingsService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.rows = SystemSettingRepository(db)
        self.audit = AuditService(db)

    def current(self) -> SystemSettingsValues:
        row = self.rows.get(SETTINGS_ROW_ID)
        if row is None:
            return default_settings()
        # Fields added in later versions get their defaults from the schema.
        return SystemSettingsValues.model_validate(row.values)

    def read(self) -> SystemSettingsRead:
        row = self.rows.get(SETTINGS_ROW_ID)
        return SystemSettingsRead(
            **self.current().model_dump(),
            updated_at=row.updated_at if row else None,
            updated_by=row.updated_by if row else None,
        )

    def replace(self, admin: User, data: SystemSettingsValues) -> SystemSettingsRead:
        """Save the whole set at once; the audit entry names the changed fields."""
        check_rule_templates(data.rule_templates)
        changed = changed_fields(self.current(), data)
        row = self.rows.get(SETTINGS_ROW_ID) or self.rows.add(SystemSetting(values={}))
        row.values = data.model_dump(mode="json")
        row.updated_by = admin.id
        if changed:
            self.audit.record(AuditAction.SETTINGS_CHANGED, admin.id, "settings", changed=changed)
        self.db.commit()
        return self.read()
