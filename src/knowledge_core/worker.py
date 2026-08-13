from __future__ import annotations

import argparse
import asyncio
import socket
from uuid import uuid4

from knowledge_core.classification.base import DocumentClassifier
from knowledge_core.classification.ollama import OllamaDocumentClassifier
from knowledge_core.config import get_settings
from knowledge_core.db.session import async_session_factory, engine
from knowledge_core.parsing.registry import ParserRegistry, build_default_registry
from knowledge_core.services.classification import (
    mark_classification_failed,
    process_classification_job,
)
from knowledge_core.services.import_worker import mark_import_failed, process_import_job
from knowledge_core.services.jobs import claim_next_job, mark_job_failed
from knowledge_core.services.parse_worker import mark_parse_failed, process_parse_job
from knowledge_core.storage.content_store import ContentAddressedStore
from knowledge_core.storage.normalized_store import NormalizedDocumentStore


async def run_once(
    worker_id: str,
    store: ContentAddressedStore | None = None,
    registry: ParserRegistry | None = None,
    normalized_store: NormalizedDocumentStore | None = None,
    classifier: DocumentClassifier | None = None,
) -> bool:
    settings = get_settings()
    store = store or ContentAddressedStore(
        settings.originals_dir, settings.import_roots, settings.max_import_size_bytes
    )
    registry = registry or build_default_registry()
    normalized_store = normalized_store or NormalizedDocumentStore(settings.normalized_dir)
    classifier = classifier or OllamaDocumentClassifier(
        settings.local_model_base_url,
        settings.classification_model,
        settings.classification_timeout_seconds,
    )
    async with async_session_factory() as session:
        job = await claim_next_job(session, worker_id, settings.worker_lease_seconds)
    if job is None:
        return False

    try:
        if job.job_type == "import_local_file":
            async with async_session_factory() as session:
                await process_import_job(session, store, job)
        elif job.job_type == "parse_document":
            async with async_session_factory() as session:
                await process_parse_job(
                    session,
                    registry,
                    normalized_store,
                    job,
                    settings.max_import_size_bytes,
                    settings.max_parse_pages,
                )
        elif job.job_type == "classify_document":
            async with async_session_factory() as session:
                await process_classification_job(
                    session,
                    classifier,
                    normalized_store,
                    job,
                    settings.classification_max_chars,
                )
        else:
            raise ValueError(f"Unsupported job type: {job.job_type}")
    except Exception as exc:
        if job.job_type == "import_local_file":
            async with async_session_factory() as session:
                await mark_import_failed(session, job, type(exc).__name__, str(exc))
        elif job.job_type == "parse_document":
            async with async_session_factory() as session:
                await mark_parse_failed(session, job, type(exc).__name__, str(exc))
        elif job.job_type == "classify_document":
            async with async_session_factory() as session:
                await mark_classification_failed(session, job, type(exc).__name__, str(exc))
        else:
            async with async_session_factory() as session:
                await mark_job_failed(session, job, type(exc).__name__, str(exc))
        return False
    return True


async def run_forever(worker_id: str, poll_seconds: float) -> None:
    settings = get_settings()
    store = ContentAddressedStore(
        settings.originals_dir, settings.import_roots, settings.max_import_size_bytes
    )
    registry = build_default_registry()
    normalized_store = NormalizedDocumentStore(settings.normalized_dir)
    classifier = OllamaDocumentClassifier(
        settings.local_model_base_url,
        settings.classification_model,
        settings.classification_timeout_seconds,
    )
    while True:
        processed = await run_once(worker_id, store, registry, normalized_store, classifier)
        if not processed:
            await asyncio.sleep(poll_seconds)


async def _main_async(once: bool, poll_seconds: float, worker_id: str) -> None:
    try:
        if once:
            await run_once(worker_id)
        else:
            await run_forever(worker_id, poll_seconds)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="knowledge-core background worker")
    parser.add_argument("--once", action="store_true", help="Process at most one job")
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    args = parser.parse_args()
    worker_id = f"{socket.gethostname()}-{uuid4().hex[:8]}"
    asyncio.run(_main_async(args.once, args.poll_seconds, worker_id))


if __name__ == "__main__":
    main()
