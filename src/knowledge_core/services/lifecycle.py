from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.models.document import Document, DocumentVersion
from knowledge_core.models.lifecycle import DocumentLifecycleEvent

SYSTEM_ACTOR = "system"
LOCAL_OWNER = "local_owner"

VERSION_TRANSITIONS: dict[str, frozenset[str]] = {
    "stored": frozenset({"parsing"}),
    "failed_parse": frozenset({"parsing"}),
    "parsing": frozenset({"classifying", "failed_parse"}),
    "parsed": frozenset({"classifying"}),
    "failed_classification": frozenset({"classifying"}),
    "classifying": frozenset({"awaiting_review", "failed_classification"}),
    "awaiting_review": frozenset({"ready_for_indexing"}),
    "classified": frozenset({"ready_for_indexing"}),
    "ready_for_indexing": frozenset({"indexing"}),
    "failed_index": frozenset({"indexing"}),
    "indexing": frozenset({"published", "failed_index"}),
}


class InvalidVersionTransitionError(ValueError):
    """A document version lifecycle transition violates the state machine."""


def validate_version_transition(from_state: str, to_state: str) -> None:
    if from_state == to_state:
        return
    if to_state not in VERSION_TRANSITIONS.get(from_state, frozenset()):
        raise InvalidVersionTransitionError(
            f"Invalid document version transition: {from_state} -> {to_state}"
        )


def record_version_stored(
    session: AsyncSession,
    version: DocumentVersion,
    *,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        DocumentLifecycleEvent(
            document_id=version.document_id,
            document_version_id=version.id,
            event_type="version_stored",
            from_state=None,
            to_state="stored",
            actor=SYSTEM_ACTOR,
            details=details or {},
            occurred_at=datetime.now(UTC),
        )
    )


def transition_version(
    session: AsyncSession,
    version: DocumentVersion,
    to_state: str,
    event_type: str,
    *,
    actor: str = SYSTEM_ACTOR,
    reason: str | None = None,
    details: dict[str, Any] | None = None,
) -> bool:
    from_state = version.status
    if from_state == to_state:
        return False
    validate_version_transition(from_state, to_state)
    session.add(
        DocumentLifecycleEvent(
            document_id=version.document_id,
            document_version_id=version.id,
            event_type=event_type,
            from_state=from_state,
            to_state=to_state,
            actor=actor,
            reason=reason,
            details=details or {},
            occurred_at=datetime.now(UTC),
        )
    )
    version.status = to_state
    if to_state == "published":
        version.published_at = datetime.now(UTC)
    return True


def set_document_archived(
    session: AsyncSession,
    document: Document,
    archived: bool,
    *,
    reason: str | None = None,
) -> bool:
    is_archived = document.archived_at is not None
    if is_archived == archived:
        return False
    now = datetime.now(UTC)
    document.archived_at = now if archived else None
    session.add(
        DocumentLifecycleEvent(
            document_id=document.id,
            document_version_id=document.current_version_id,
            event_type="document_archived" if archived else "document_restored",
            from_state="active" if archived else "archived",
            to_state="archived" if archived else "active",
            actor=LOCAL_OWNER,
            reason=reason,
            details={},
            occurred_at=now,
        )
    )
    return True


def record_current_version_selected(
    session: AsyncSession,
    document: Document,
    previous_version_id: UUID | None,
    selected_version: DocumentVersion,
) -> None:
    session.add(
        DocumentLifecycleEvent(
            document_id=document.id,
            document_version_id=selected_version.id,
            event_type="current_version_selected",
            from_state=selected_version.status,
            to_state=selected_version.status,
            actor=SYSTEM_ACTOR,
            details={
                "previous_version_id": (
                    str(previous_version_id) if previous_version_id is not None else None
                ),
                "selected_version_id": str(selected_version.id),
                "reason": "historical_content_reimported",
            },
            occurred_at=datetime.now(UTC),
        )
    )
