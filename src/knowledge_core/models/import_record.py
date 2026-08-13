from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from knowledge_core.db.base import Base
from knowledge_core.models.common import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from knowledge_core.models.document import Document, DocumentVersion
    from knowledge_core.models.job import Job


class ImportRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "import_records"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_import_records_idempotency_key"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    document_hint: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    assignment_hints: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    parse_job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), unique=True
    )
    classification_job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), unique=True
    )
    document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    document_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_versions.id", ondelete="SET NULL")
    )
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    job: Mapped[Job] = relationship("Job", foreign_keys=[job_id])
    parse_job: Mapped[Job | None] = relationship("Job", foreign_keys=[parse_job_id])
    classification_job: Mapped[Job | None] = relationship(
        "Job", foreign_keys=[classification_job_id]
    )
    document: Mapped[Document | None] = relationship("Document", foreign_keys=[document_id])
    document_version: Mapped[DocumentVersion | None] = relationship(
        "DocumentVersion", foreign_keys=[document_version_id]
    )
