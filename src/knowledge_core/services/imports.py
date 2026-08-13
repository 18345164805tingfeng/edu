from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.models.import_record import ImportRecord
from knowledge_core.models.job import Job
from knowledge_core.storage.content_store import ContentAddressedStore


class IdempotencyConflictError(ValueError):
    """An idempotency key was reused with a different request."""


@dataclass(frozen=True, slots=True)
class ImportCommand:
    source_path: Path
    document_hint: dict[str, Any]
    assignment_hints: list[dict[str, Any]]

    def request_hash(self) -> str:
        canonical = json.dumps(
            {
                "source_type": "local_path",
                "source_path": str(self.source_path.resolve()),
                "document_hint": self.document_hint,
                "assignment_hints": self.assignment_hints,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def create_import(
    session: AsyncSession,
    store: ContentAddressedStore,
    command: ImportCommand,
    idempotency_key: str,
) -> ImportRecord:
    resolved_source = store.validate_source(command.source_path)
    request_hash = command.request_hash()
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": idempotency_key},
    )
    existing = await session.scalar(
        select(ImportRecord).where(ImportRecord.idempotency_key == idempotency_key)
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflictError(
                "Idempotency-Key has already been used for a different import request"
            )
        return existing

    job = Job(
        job_type="import_local_file",
        status="pending",
        priority=0,
        attempt_count=0,
        max_attempts=3,
        available_at=datetime.now(UTC),
        input={},
    )
    session.add(job)
    await session.flush()

    record = ImportRecord(
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        source_type="local_path",
        source_path=str(resolved_source),
        status="pending",
        document_hint=command.document_hint,
        assignment_hints=command.assignment_hints,
        job_id=job.id,
    )
    session.add(record)
    await session.flush()
    job.input = {"import_id": str(record.id)}
    await session.commit()
    await session.refresh(record)
    return record


async def get_import(session: AsyncSession, import_id: UUID) -> ImportRecord | None:
    return await session.get(ImportRecord, import_id)
