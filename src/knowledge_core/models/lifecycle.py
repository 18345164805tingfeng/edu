from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from knowledge_core.db.base import Base
from knowledge_core.models.common import UUIDPrimaryKeyMixin


class DocumentLifecycleEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "document_lifecycle_events"
    __table_args__ = (
        CheckConstraint("length(event_type) > 0", name="nonempty_event_type"),
        CheckConstraint("length(to_state) > 0", name="nonempty_to_state"),
        CheckConstraint("length(actor) > 0", name="nonempty_actor"),
        Index("ix_document_lifecycle_events_document_occurred", "document_id", "occurred_at"),
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_versions.id", ondelete="SET NULL"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    from_state: Mapped[str | None] = mapped_column(String(32))
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
