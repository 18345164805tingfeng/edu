from __future__ import annotations

import argparse
import asyncio
import socket
from uuid import uuid4

from knowledge_core.config import get_settings
from knowledge_core.db.session import async_session_factory, engine
from knowledge_core.services.import_worker import mark_import_failed, process_import_job
from knowledge_core.services.jobs import claim_next_job, mark_job_failed
from knowledge_core.storage.content_store import ContentAddressedStore


async def run_once(worker_id: str) -> bool:
    settings = get_settings()
    store = ContentAddressedStore(
        originals_dir=settings.originals_dir,
        import_roots=settings.import_roots,
        max_size_bytes=settings.max_import_size_bytes,
    )
    async with async_session_factory() as session:
        job = await claim_next_job(session, worker_id, settings.worker_lease_seconds)
    if job is None:
        return False

    try:
        if job.job_type != "import_local_file":
            raise ValueError(f"Unsupported job type: {job.job_type}")
        async with async_session_factory() as session:
            await process_import_job(session, store, job)
    except Exception as exc:
        async with async_session_factory() as session:
            await mark_import_failed(session, job, type(exc).__name__, str(exc))
        async with async_session_factory() as session:
            await mark_job_failed(session, job, type(exc).__name__, str(exc))
        return False
    return True


async def run_forever(worker_id: str, poll_seconds: float) -> None:
    while True:
        processed = await run_once(worker_id)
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
