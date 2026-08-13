"""Add parsing artifact state.

Revision ID: 20260814_0003
Revises: 20260813_0002
Create Date: 2026-08-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260814_0003"
down_revision: str | None = "20260813_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("import_records", sa.Column("parse_job_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint(
        "uq_import_records_parse_job_id", "import_records", ["parse_job_id"]
    )
    op.create_foreign_key(
        "fk_import_records_parse_job_id_jobs",
        "import_records",
        "jobs",
        ["parse_job_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "document_versions",
        sa.Column("normalized_manifest_sha256", sa.String(length=64), nullable=True),
    )
    op.add_column("document_versions", sa.Column("block_count", sa.Integer(), nullable=True))
    op.add_column(
        "document_versions", sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "document_versions",
        sa.Column("parse_error", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        "nonnegative_block_count",
        "document_versions",
        "block_count IS NULL OR block_count >= 0",
    )
    op.create_check_constraint(
        "valid_manifest_sha256",
        "document_versions",
        "normalized_manifest_sha256 IS NULL OR normalized_manifest_sha256 ~ '^[0-9a-f]{64}$'",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_document_versions_valid_manifest_sha256",
        "document_versions",
        type_="check",
    )
    op.drop_constraint(
        "ck_document_versions_nonnegative_block_count",
        "document_versions",
        type_="check",
    )
    op.drop_column("document_versions", "parse_error")
    op.drop_column("document_versions", "parsed_at")
    op.drop_column("document_versions", "block_count")
    op.drop_column("document_versions", "normalized_manifest_sha256")
    op.drop_constraint("fk_import_records_parse_job_id_jobs", "import_records", type_="foreignkey")
    op.drop_constraint("uq_import_records_parse_job_id", "import_records", type_="unique")
    op.drop_column("import_records", "parse_job_id")
