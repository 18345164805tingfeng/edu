from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from knowledge_core.db.base import Base
from knowledge_core.models.common import TimestampMixin, UUIDPrimaryKeyMixin


class StoredFile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stored_files"
    __table_args__ = (
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="valid_sha256"),
        CheckConstraint("size_bytes >= 0", name="nonnegative_size"),
    )

    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocumentSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "document_sources"
    __table_args__ = (
        CheckConstraint("source_type = 'local_path'", name="valid_source_type"),
        CheckConstraint("length(canonical_path) > 0", name="nonempty_canonical_path"),
        CheckConstraint("last_content_sha256 ~ '^[0-9a-f]{64}$'", name="valid_sha256"),
        CheckConstraint("last_size_bytes >= 0", name="nonnegative_size"),
        CheckConstraint("last_modified_ns >= 0", name="nonnegative_modified_ns"),
    )

    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    canonical_path: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    last_content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    last_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_modified_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "documents"

    title: Mapped[str] = mapped_column(Text, nullable=False)
    document_kind: Mapped[str] = mapped_column(String(50), nullable=False, default="document")
    language_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, nullable=False
    )
    current_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_versions.id", use_alter=True, name="fk_documents_current_version")
    )
    document_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, default=dict, nullable=False
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    versions: Mapped[list[DocumentVersion]] = relationship(
        back_populates="document",
        foreign_keys="DocumentVersion.document_id",
        cascade="all, delete-orphan",
    )
    current_version: Mapped[DocumentVersion | None] = relationship(
        foreign_keys=[current_version_id], post_update=True
    )


class DocumentVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint(
            "document_id", "version_number", name="uq_document_versions_document_version_number"
        ),
        UniqueConstraint(
            "document_id",
            "content_sha256",
            name="uq_document_versions_document_content_sha256",
        ),
        CheckConstraint("version_number > 0", name="positive_version"),
        CheckConstraint("page_count IS NULL OR page_count >= 0", name="nonnegative_pages"),
        CheckConstraint("block_count IS NULL OR block_count >= 0", name="nonnegative_block_count"),
        CheckConstraint("content_sha256 ~ '^[0-9a-f]{64}$'", name="valid_sha256"),
        CheckConstraint(
            "normalized_manifest_sha256 IS NULL OR normalized_manifest_sha256 ~ '^[0-9a-f]{64}$'",
            name="valid_manifest_sha256",
        ),
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_file_id: Mapped[UUID] = mapped_column(
        ForeignKey("stored_files.id", ondelete="RESTRICT"), nullable=False
    )
    source_filename: Mapped[str] = mapped_column(Text, nullable=False)
    source_mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="discovered")
    parser_name: Mapped[str | None] = mapped_column(String(100))
    parser_version: Mapped[str | None] = mapped_column(String(100))
    parser_config_hash: Mapped[str | None] = mapped_column(String(64))
    normalized_manifest_path: Mapped[str | None] = mapped_column(Text)
    normalized_manifest_sha256: Mapped[str | None] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)
    block_count: Mapped[int | None] = mapped_column(Integer)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parse_error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    classification_error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    document: Mapped[Document] = relationship(back_populates="versions", foreign_keys=[document_id])
    source_file: Mapped[StoredFile] = relationship()
