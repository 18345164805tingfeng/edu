from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from knowledge_core.api.dependencies import get_content_store
from knowledge_core.db.session import engine, get_session
from knowledge_core.main import create_app
from knowledge_core.parsing.registry import ParserRegistry
from knowledge_core.parsing.text_parser import PlainTextParser
from knowledge_core.services.import_worker import process_import_job
from knowledge_core.services.jobs import claim_next_job
from knowledge_core.services.parse_worker import process_parse_job
from knowledge_core.storage.content_store import ContentAddressedStore
from knowledge_core.storage.normalized_store import NormalizedDocumentStore

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("KC_RUN_INTEGRATION") != "1",
        reason="Set KC_RUN_INTEGRATION=1 to run PostgreSQL integration tests",
    ),
]


@pytest.mark.asyncio
async def test_local_file_import_end_to_end(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    source = inbox / "linear-algebra.txt"
    source.write_text("矩阵乘法不满足交换律。", encoding="utf-8")
    store = ContentAddressedStore(tmp_path / "objects", [inbox], 1024 * 1024)
    normalized_store = NormalizedDocumentStore(tmp_path / "normalized")
    registry = ParserRegistry([PlainTextParser()])

    async with engine.connect() as connection:
        outer_transaction = await connection.begin()
        test_sessions = async_sessionmaker(
            bind=connection,
            class_=AsyncSession,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )

        async def override_session() -> AsyncIterator[AsyncSession]:
            async with test_sessions() as session:
                yield session

        app = create_app()
        app.dependency_overrides[get_session] = override_session
        app.dependency_overrides[get_content_store] = lambda: store
        transport = ASGITransport(app=app)

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            accepted = await client.post(
                "/api/v1/imports",
                headers={"Idempotency-Key": "integration-import-linear-algebra"},
                json={
                    "source": {"type": "local_path", "path": str(source)},
                    "document_hint": {"title": "线性代数测试资料"},
                },
            )
            assert accepted.status_code == 202
            accepted_body = accepted.json()

            repeated = await client.post(
                "/api/v1/imports",
                headers={"Idempotency-Key": "integration-import-linear-algebra"},
                json={
                    "source": {"type": "local_path", "path": str(source)},
                    "document_hint": {"title": "线性代数测试资料"},
                },
            )
            assert repeated.json()["import_id"] == accepted_body["import_id"]

            async with test_sessions() as session:
                job = await claim_next_job(session, "integration-worker", lease_seconds=30)
            assert job is not None
            async with test_sessions() as session:
                record = await process_import_job(session, store, job)

            async with test_sessions() as session:
                parse_job = await claim_next_job(session, "integration-worker", lease_seconds=30)
            assert parse_job is not None
            assert parse_job.job_type == "parse_document"
            async with test_sessions() as session:
                record = await process_parse_job(
                    session,
                    registry,
                    normalized_store,
                    parse_job,
                    max_file_size=1024 * 1024,
                    max_num_pages=100,
                )

            imported = await client.get(f"/api/v1/imports/{record.id}")
            job_response = await client.get(f"/api/v1/jobs/{job.id}")
            parse_job_response = await client.get(f"/api/v1/jobs/{parse_job.id}")
            document = await client.get(f"/api/v1/documents/{record.document_id}")
            documents = await client.get("/api/v1/documents")

        assert imported.json()["status"] == "awaiting_review"
        assert job_response.json()["status"] == "succeeded"
        assert parse_job_response.json()["status"] == "succeeded"
        assert document.json()["current_version"]["status"] == "parsed"
        assert document.json()["current_version"]["parser_name"] == "plain_text"
        assert document.json()["current_version"]["block_count"] == 1
        assert any(item["title"] == "线性代数测试资料" for item in documents.json()["items"])
        assert list((tmp_path / "objects").rglob("original*"))
        assert list((tmp_path / "normalized").rglob("manifest.json"))

        await outer_transaction.rollback()

    await engine.dispose()
