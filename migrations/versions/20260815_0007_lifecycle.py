"""Add document lifecycle audit events.

Revision ID: 20260815_0007
Revises: 20260814_0006
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260815_0007"
down_revision: str | None = "20260814_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_lifecycle_events",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("from_state", sa.String(length=32), nullable=True),
        sa.Column("to_state", sa.String(length=32), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "length(actor) > 0", name=op.f("ck_document_lifecycle_events_nonempty_actor")
        ),
        sa.CheckConstraint(
            "length(event_type) > 0", name=op.f("ck_document_lifecycle_events_nonempty_event_type")
        ),
        sa.CheckConstraint(
            "length(to_state) > 0", name=op.f("ck_document_lifecycle_events_nonempty_to_state")
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["document_version_id"], ["document_versions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_lifecycle_events")),
    )
    op.create_index(
        op.f("ix_document_lifecycle_events_document_id"),
        "document_lifecycle_events",
        ["document_id"],
    )
    op.create_index(
        op.f("ix_document_lifecycle_events_document_version_id"),
        "document_lifecycle_events",
        ["document_version_id"],
    )
    op.create_index(
        "ix_document_lifecycle_events_document_occurred",
        "document_lifecycle_events",
        ["document_id", "occurred_at"],
    )
    op.execute(
        "UPDATE document_versions SET status = 'ready_for_indexing' WHERE status = 'classified'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE document_versions SET status = 'classified' WHERE status = 'ready_for_indexing'"
    )
    op.drop_index(
        "ix_document_lifecycle_events_document_occurred",
        table_name="document_lifecycle_events",
    )
    op.drop_index(
        op.f("ix_document_lifecycle_events_document_version_id"),
        table_name="document_lifecycle_events",
    )
    op.drop_index(
        op.f("ix_document_lifecycle_events_document_id"),
        table_name="document_lifecycle_events",
    )
    op.drop_table("document_lifecycle_events")
