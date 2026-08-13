"""Add local classification suggestions and confirmed assignments.

Revision ID: 20260814_0005
Revises: 20260814_0004
Create Date: 2026-08-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260814_0005"
down_revision: str | None = "20260814_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "document_versions",
        sa.Column(
            "classification_error",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column("import_records", sa.Column("classification_job_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint(
        "uq_import_records_classification_job_id",
        "import_records",
        ["classification_job_id"],
    )
    op.create_foreign_key(
        "fk_import_records_classification_job_id_jobs",
        "import_records",
        "jobs",
        ["classification_job_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "document_classification_suggestions",
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("subject_name", sa.String(length=255), nullable=False),
        sa.Column("course_name", sa.String(length=255), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("classifier_name", sa.String(length=100), nullable=False),
        sa.Column("model_name", sa.String(length=255), nullable=False),
        sa.Column("result_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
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
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_document_classification_suggestions_valid_confidence"),
        ),
        sa.CheckConstraint(
            "rank > 0", name=op.f("ck_document_classification_suggestions_positive_rank")
        ),
        sa.CheckConstraint(
            "role IN ('primary', 'supplementary', 'exercise', 'reference')",
            name=op.f("ck_document_classification_suggestions_valid_role"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected')",
            name=op.f("ck_document_classification_suggestions_valid_status"),
        ),
        sa.CheckConstraint(
            "result_hash ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_document_classification_suggestions_valid_result_hash"),
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name=op.f(
                "fk_document_classification_suggestions_document_version_id_document_versions"
            ),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_classification_suggestions")),
        sa.UniqueConstraint(
            "document_version_id",
            "rank",
            name="uq_classification_suggestions_version_rank",
        ),
    )
    op.create_index(
        op.f("ix_document_classification_suggestions_document_version_id"),
        "document_classification_suggestions",
        ["document_version_id"],
        unique=False,
    )
    op.create_table(
        "document_assignments",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("source_suggestion_id", sa.Uuid(), nullable=True),
        sa.Column("confirmed_by", sa.String(length=100), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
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
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_document_assignments_valid_confidence"),
        ),
        sa.CheckConstraint(
            "role IN ('primary', 'supplementary', 'exercise', 'reference')",
            name=op.f("ck_document_assignments_valid_role"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_document_assignments_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_assignments_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name=op.f("fk_document_assignments_document_version_id_document_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_suggestion_id"],
            ["document_classification_suggestions.id"],
            name=op.f(
                "fk_document_assignments_source_suggestion_id_document_classification_suggestions"
            ),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_document_assignments_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_assignments")),
        sa.UniqueConstraint(
            "source_suggestion_id", name=op.f("uq_document_assignments_source_suggestion_id")
        ),
        sa.UniqueConstraint(
            "document_id",
            "subject_id",
            "course_id",
            "role",
            name="uq_document_assignments_scope_role",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        op.f("ix_document_assignments_document_id"),
        "document_assignments",
        ["document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_document_assignments_document_id"), table_name="document_assignments")
    op.drop_table("document_assignments")
    op.drop_index(
        op.f("ix_document_classification_suggestions_document_version_id"),
        table_name="document_classification_suggestions",
    )
    op.drop_table("document_classification_suggestions")
    op.drop_constraint(
        "fk_import_records_classification_job_id_jobs", "import_records", type_="foreignkey"
    )
    op.drop_constraint("uq_import_records_classification_job_id", "import_records", type_="unique")
    op.drop_column("import_records", "classification_job_id")
    op.execute("ALTER TABLE document_versions DROP COLUMN IF EXISTS classification_error")
