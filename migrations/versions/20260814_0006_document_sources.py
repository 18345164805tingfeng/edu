"""Add stable local source identity for document versioning.

Revision ID: 20260814_0006
Revises: 20260814_0005
Create Date: 2026-08-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260814_0006"
down_revision: str | None = "20260814_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("document_versions", sa.Column("source_filename", sa.Text(), nullable=True))
    op.add_column(
        "document_versions", sa.Column("source_mime_type", sa.String(length=255), nullable=True)
    )
    op.execute(
        """
        UPDATE document_versions AS version
        SET source_filename = stored.original_filename,
            source_mime_type = stored.mime_type
        FROM stored_files AS stored
        WHERE stored.id = version.source_file_id
        """
    )
    op.alter_column("document_versions", "source_filename", nullable=False)
    op.alter_column("document_versions", "source_mime_type", nullable=False)
    op.create_table(
        "document_sources",
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("canonical_path", sa.Text(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("last_content_sha256", sa.String(length=64), nullable=False),
        sa.Column("last_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("last_modified_ns", sa.BigInteger(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "last_size_bytes >= 0", name=op.f("ck_document_sources_nonnegative_size")
        ),
        sa.CheckConstraint(
            "last_modified_ns >= 0",
            name=op.f("ck_document_sources_nonnegative_modified_ns"),
        ),
        sa.CheckConstraint(
            "length(canonical_path) > 0",
            name=op.f("ck_document_sources_nonempty_canonical_path"),
        ),
        sa.CheckConstraint(
            "source_type = 'local_path'",
            name=op.f("ck_document_sources_valid_source_type"),
        ),
        sa.CheckConstraint(
            "last_content_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_document_sources_valid_sha256"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_sources_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_sources")),
        sa.UniqueConstraint("canonical_path", name=op.f("uq_document_sources_canonical_path")),
    )
    op.create_index(
        op.f("ix_document_sources_document_id"),
        "document_sources",
        ["document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_document_sources_document_id"), table_name="document_sources")
    op.drop_table("document_sources")
    op.execute("ALTER TABLE document_versions DROP COLUMN IF EXISTS source_mime_type")
    op.execute("ALTER TABLE document_versions DROP COLUMN IF EXISTS source_filename")
