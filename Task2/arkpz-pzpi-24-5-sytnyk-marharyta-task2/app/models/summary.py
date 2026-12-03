"""Condition summaries prepared by the large language model."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin
from app.models.enums import SummaryStatus, db_enum


class Summary(CreatedAtMixin, Base):
    """Summary of condition changes for a period with references to records.

    ``content`` keeps the validated structured answer:
    ``{"items": [{"text": ..., "refs": ["E-12", "I-7"]}], "draft_tasks": [...]}``.
    """

    __tablename__ = "summaries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"), index=True
    )
    plot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"))
    period_start: Mapped[datetime]
    period_end: Mapped[datetime]
    locale: Mapped[str] = mapped_column(String(5), default="uk", nullable=False)
    status: Mapped[SummaryStatus] = mapped_column(
        db_enum(SummaryStatus, "summary_status"), default=SummaryStatus.PENDING
    )
    content: Mapped[dict[str, Any] | None]
    model_name: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
