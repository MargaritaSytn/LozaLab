"""Administration of the system (available to system administrators only)."""

from fastapi import APIRouter

from app.api.deps import AdminUser, DbSession
from app.core.security import utc_now
from app.schemas.admin import FarmProcessingRead
from app.schemas.common import ERROR_RESPONSES
from app.services.processing_service import ProcessingService

router = APIRouter(prefix="/admin", responses=ERROR_RESPONSES, tags=["admin"])


@router.post(
    "/processing:run",
    response_model=list[FarmProcessingRead],
    summary="Run aggregation, rules and task planning for all farms now",
)
def run_processing(_admin: AdminUser, db: DbSession) -> list[FarmProcessingRead]:
    reports = ProcessingService(db).run_all(utc_now())
    return [FarmProcessingRead(**report.as_dict()) for report in reports]
