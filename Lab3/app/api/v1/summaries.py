"""Condition summaries with draft inspection tasks."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession, Page, RequestLocale, set_total
from app.schemas.common import ERROR_RESPONSES, ErrorResponse
from app.schemas.work import SummaryRead, SummaryRequest
from app.services.summary_service import SummaryService

router = APIRouter(responses=ERROR_RESPONSES, tags=["summaries"])


@router.post(
    "/farms/{farm_id}/summaries",
    response_model=SummaryRead,
    status_code=status.HTTP_201_CREATED,
    responses={429: {"model": ErrorResponse, "description": "Daily summary limit reached"}},
    summary="Summarize the period in the request language and propose draft tasks",
)
def request_summary(
    farm_id: uuid.UUID,
    data: SummaryRequest,
    user: CurrentUser,
    db: DbSession,
    locale: RequestLocale,
) -> SummaryRead:
    return SummaryRead.model_validate(
        SummaryService(db).request_summary(user, farm_id, data, locale)
    )


@router.get("/farms/{farm_id}/summaries", response_model=list[SummaryRead])
def list_summaries(
    farm_id: uuid.UUID, user: CurrentUser, db: DbSession, page: Page, response: Response
) -> list[SummaryRead]:
    items, total = SummaryService(db).list_summaries(user, farm_id, page.limit, page.offset)
    set_total(response, total)
    return [SummaryRead.model_validate(item) for item in items]


@router.get("/summaries/{summary_id}", response_model=SummaryRead)
def get_summary(summary_id: uuid.UUID, user: CurrentUser, db: DbSession) -> SummaryRead:
    return SummaryRead.model_validate(SummaryService(db).get_summary(user, summary_id))
