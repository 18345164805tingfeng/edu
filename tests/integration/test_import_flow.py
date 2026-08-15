from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from knowledge_core.api.dependencies import get_content_store
from knowledge_core.classification.models import ClassificationCandidate, ClassificationResult
from knowledge_core.db.session import engine, get_session
from knowledge_core.main import create_app
from knowledge_core.models.document import DocumentVersion
from knowledge_core.models.import_record import ImportRecord
from knowledge_core.models.job import Job
from knowledge_core.parsing.registry import ParserRegistry
from knowledge_core.parsing.text_parser import PlainTextParser
from knowledge_core.services.classification import process_classification_job
from knowledge_core.services.import_worker import process_import_job
from knowledge_core.services.jobs import claim_next_job, mark_job_failed, mark_job_succeeded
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
    class FakeLocalClassifier:
        name = "fake_local"
        model_name = "test-local-model"

        def classify(
            self,
            title: str,
            text: str,
            existing_taxonomy: list[dict[str, object]],
        ) -> ClassificationResult:
            assert title == "线性代数测试资料"
            assert "矩阵乘法" in text
            assert existing_taxonomy in (
                [],
                [{"subject": "数学", "courses": ["线性代数"]}],
            )
            return ClassificationResult(
                candidates=[
                    ClassificationCandidate(
                        subject_name="数学",
                        course_name="线性代数",
                        role="primary",
                        confidence=0.97,
                        rationale="内容讨论矩阵乘法。",
                    )
                ],
                language_codes=["zh-CN"],
            )

    inbox = tmp_path / "inbox"
    inbox.mkdir()
    source = inbox / "linear-algebra.txt"
    initial_content = "矩阵乘法不满足交换律。"
    changed_content = "矩阵乘法不满足交换律。新增: 逆矩阵。"
    source.write_text(initial_content, encoding="utf-8")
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

            async with test_sessions() as session:
                classification_job = await claim_next_job(
                    session, "integration-worker", lease_seconds=30
                )
            assert classification_job is not None
            assert classification_job.job_type == "classify_document"
            async with test_sessions() as session:
                record = await process_classification_job(
                    session,
                    FakeLocalClassifier(),
                    normalized_store,
                    classification_job,
                    max_chars=4000,
                )

            imported = await client.get(f"/api/v1/imports/{record.id}")
            job_response = await client.get(f"/api/v1/jobs/{job.id}")
            parse_job_response = await client.get(f"/api/v1/jobs/{parse_job.id}")
            classification_job_response = await client.get(f"/api/v1/jobs/{classification_job.id}")
            document = await client.get(f"/api/v1/documents/{record.document_id}")
            documents = await client.get("/api/v1/documents")
            classification = await client.get(
                f"/api/v1/documents/{record.document_id}/classification"
            )
            suggestion_id = classification.json()["suggestions"][0]["id"]
            confirmed = await client.post(
                f"/api/v1/documents/{record.document_id}/classification/confirm",
                json={"suggestion_id": suggestion_id},
            )
            repeated_confirmation = await client.post(
                f"/api/v1/documents/{record.document_id}/classification/confirm",
                json={"suggestion_id": suggestion_id},
            )
            subjects = await client.get("/api/v1/subjects")

            unchanged_accepted = await client.post(
                "/api/v1/imports",
                headers={"Idempotency-Key": "integration-import-unchanged"},
                json={
                    "source": {"type": "local_path", "path": str(source)},
                    "document_hint": {"title": "线性代数测试资料"},
                },
            )
            async with test_sessions() as session:
                unchanged_job = await claim_next_job(
                    session, "integration-worker", lease_seconds=30
                )
            assert unchanged_job is not None
            async with test_sessions() as session:
                unchanged_record = await process_import_job(session, store, unchanged_job)

            source.write_text(changed_content, encoding="utf-8")
            changed_accepted = await client.post(
                "/api/v1/imports",
                headers={"Idempotency-Key": "integration-import-version-2"},
                json={
                    "source": {"type": "local_path", "path": str(source)},
                    "document_hint": {"title": "线性代数测试资料"},
                },
            )
            async with test_sessions() as session:
                changed_import_job = await claim_next_job(
                    session, "integration-worker", lease_seconds=30
                )
            assert changed_import_job is not None
            async with test_sessions() as session:
                changed_record = await process_import_job(session, store, changed_import_job)
            async with test_sessions() as session:
                changed_parse_job = await claim_next_job(
                    session, "integration-worker", lease_seconds=30
                )
            assert changed_parse_job is not None
            async with test_sessions() as session:
                changed_record = await process_parse_job(
                    session,
                    registry,
                    normalized_store,
                    changed_parse_job,
                    max_file_size=1024 * 1024,
                    max_num_pages=100,
                )
            async with test_sessions() as session:
                changed_classification_job = await claim_next_job(
                    session, "integration-worker", lease_seconds=30
                )
            assert changed_classification_job is not None
            async with test_sessions() as session:
                changed_record = await process_classification_job(
                    session,
                    FakeLocalClassifier(),
                    normalized_store,
                    changed_classification_job,
                    max_chars=4000,
                )
            changed_classification = await client.get(
                f"/api/v1/documents/{changed_record.document_id}/classification"
            )
            changed_confirmed = await client.post(
                f"/api/v1/documents/{changed_record.document_id}/classification/confirm",
                json={"suggestion_id": changed_classification.json()["suggestions"][0]["id"]},
            )
            versions = await client.get(f"/api/v1/documents/{changed_record.document_id}/versions")

            source.write_text(initial_content, encoding="utf-8")
            await client.post(
                "/api/v1/imports",
                headers={"Idempotency-Key": "integration-import-revert-v1"},
                json={"source": {"type": "local_path", "path": str(source)}},
            )
            async with test_sessions() as session:
                revert_job = await claim_next_job(session, "integration-worker", lease_seconds=30)
            assert revert_job is not None
            async with test_sessions() as session:
                reverted_record = await process_import_job(session, store, revert_job)

            source.write_text(changed_content, encoding="utf-8")
            await client.post(
                "/api/v1/imports",
                headers={"Idempotency-Key": "integration-import-restore-v2"},
                json={"source": {"type": "local_path", "path": str(source)}},
            )
            async with test_sessions() as session:
                restore_job = await claim_next_job(session, "integration-worker", lease_seconds=30)
            assert restore_job is not None
            async with test_sessions() as session:
                restored_version_record = await process_import_job(session, store, restore_job)
            versions_after_restore = await client.get(
                f"/api/v1/documents/{changed_record.document_id}/versions"
            )
            archived = await client.post(
                f"/api/v1/documents/{changed_record.document_id}/archive",
                json={"reason": "integration lifecycle check"},
            )
            repeated_archive = await client.post(
                f"/api/v1/documents/{changed_record.document_id}/archive", json={}
            )
            hidden_documents = await client.get("/api/v1/documents")
            documents_with_archived = await client.get(
                "/api/v1/documents", params={"include_archived": True}
            )
            restored = await client.post(
                f"/api/v1/documents/{changed_record.document_id}/restore",
                json={"reason": "integration lifecycle check complete"},
            )
            repeated_restore = await client.post(
                f"/api/v1/documents/{changed_record.document_id}/restore", json={}
            )
            visible_documents = await client.get("/api/v1/documents")
            lifecycle = await client.get(
                f"/api/v1/documents/{changed_record.document_id}/lifecycle"
            )
            record = changed_record
            parse_job = changed_parse_job

            async with test_sessions() as session:
                failed_job = Job(
                    job_type="integration_failure",
                    status="pending",
                    max_attempts=1,
                    available_at=datetime.now(UTC),
                    input={},
                )
                session.add(failed_job)
                await session.commit()
                await session.refresh(failed_job)
                failed_job_id = failed_job.id
            async with test_sessions() as session:
                claimed_failed_job = await claim_next_job(
                    session, "integration-failing-worker", lease_seconds=30
                )
            assert claimed_failed_job is not None
            assert claimed_failed_job.id == failed_job_id
            async with test_sessions() as session:
                await mark_job_failed(
                    session,
                    claimed_failed_job,
                    "IntegrationFailure",
                    "expected test failure",
                )

            dead_letters = await client.get("/api/v1/jobs", params={"status": "dead_letter"})
            attempts = await client.get(f"/api/v1/jobs/{failed_job_id}/attempts")

            async with test_sessions() as session:
                lease_job = Job(
                    job_type="integration_lease",
                    status="pending",
                    max_attempts=2,
                    available_at=datetime.now(UTC),
                    input={},
                )
                session.add(lease_job)
                await session.commit()
            async with test_sessions() as session:
                stale_claim = await claim_next_job(session, "stale-worker", lease_seconds=30)
            assert stale_claim is not None
            async with test_sessions() as session:
                expiring_job = await session.get(Job, stale_claim.id, with_for_update=True)
                assert expiring_job is not None
                expiring_job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
                await session.commit()
            async with test_sessions() as session:
                current_claim = await claim_next_job(session, "current-worker", lease_seconds=30)
            assert current_claim is not None
            assert current_claim.id == stale_claim.id
            async with test_sessions() as session:
                await mark_job_succeeded(session, stale_claim)
            async with test_sessions() as session:
                still_running = await session.get(Job, current_claim.id)
                assert still_running is not None
                assert still_running.status == "running"
                assert still_running.lease_owner == "current-worker"
                await mark_job_succeeded(session, current_claim)

            async with test_sessions() as session:
                exhausted_job = Job(
                    job_type="integration_exhausted_lease",
                    status="pending",
                    max_attempts=1,
                    available_at=datetime.now(UTC),
                    input={},
                )
                session.add(exhausted_job)
                await session.commit()
            async with test_sessions() as session:
                exhausted_claim = await claim_next_job(session, "crashing-worker", lease_seconds=30)
            assert exhausted_claim is not None
            async with test_sessions() as session:
                expiring_job = await session.get(Job, exhausted_claim.id, with_for_update=True)
                assert expiring_job is not None
                expiring_job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
                await session.commit()
            async with test_sessions() as session:
                no_extra_claim = await claim_next_job(
                    session, "replacement-worker", lease_seconds=30
                )
            assert no_extra_claim is None
            exhausted_response = await client.get(f"/api/v1/jobs/{exhausted_claim.id}")
            exhausted_attempts = await client.get(f"/api/v1/jobs/{exhausted_claim.id}/attempts")

            retried = await client.post(f"/api/v1/jobs/{failed_job_id}/retry", json={})
            repeated_retry = await client.post(f"/api/v1/jobs/{failed_job_id}/retry", json={})

            async with test_sessions() as session:
                failed_parse_job = await session.get(Job, parse_job.id, with_for_update=True)
                failed_import = await session.get(ImportRecord, record.id, with_for_update=True)
                failed_version = await session.get(
                    DocumentVersion, record.document_version_id, with_for_update=True
                )
                assert failed_parse_job is not None
                assert failed_import is not None
                assert failed_version is not None
                failed_parse_job.status = "dead_letter"
                failed_parse_job.error = {"code": "SyntheticParseFailure"}
                failed_import.status = "failed_parse"
                failed_import.error = {"code": "SyntheticParseFailure"}
                failed_version.status = "failed_parse"
                failed_version.parse_error = {"code": "SyntheticParseFailure"}
                await session.commit()
            parse_retried = await client.post(f"/api/v1/jobs/{parse_job.id}/retry", json={})
            restored_import = await client.get(f"/api/v1/imports/{record.id}")
            restored_document = await client.get(f"/api/v1/documents/{record.document_id}")

        assert imported.json()["status"] == "awaiting_review"
        assert job_response.json()["status"] == "succeeded"
        assert parse_job_response.json()["status"] == "succeeded"
        assert classification_job_response.json()["status"] == "succeeded"
        assert document.json()["current_version"]["status"] == "awaiting_review"
        assert document.json()["current_version"]["parser_name"] == "plain_text"
        assert document.json()["current_version"]["block_count"] == 1
        assert any(item["title"] == "线性代数测试资料" for item in documents.json()["items"])
        assert list((tmp_path / "objects").rglob("original*"))
        assert list((tmp_path / "normalized").rglob("manifest.json"))
        assert classification.json()["suggestions"][0]["model_name"] == "test-local-model"
        assert confirmed.json()["status"] == "ready_for_indexing"
        assert confirmed.json()["assignments"][0]["confirmed_by"] == "local_owner"
        assert repeated_confirmation.status_code == 200
        assert subjects.json()["items"][0]["name"] == "数学"
        assert subjects.json()["items"][0]["courses"][0]["name"] == "线性代数"
        assert unchanged_accepted.status_code == 202
        assert unchanged_record.status == "unchanged"
        assert unchanged_record.document_id == record.document_id
        assert changed_accepted.status_code == 202
        assert changed_record.document_id == unchanged_record.document_id
        assert changed_record.document_version_id != unchanged_record.document_version_id
        assert [item["version_number"] for item in versions.json()["items"]] == [2, 1]
        assert versions.json()["items"][0]["is_current"] is True
        assert changed_confirmed.json()["status"] == "ready_for_indexing"
        assert len(changed_confirmed.json()["assignments"]) == 1
        assert reverted_record.status == "reused_version"
        assert reverted_record.document_version_id == unchanged_record.document_version_id
        assert restored_version_record.status == "reused_version"
        assert restored_version_record.document_version_id == changed_record.document_version_id
        assert versions_after_restore.json()["items"][0]["is_current"] is True
        assert archived.json()["archived_at"] is not None
        assert repeated_archive.status_code == 200
        assert not any(
            item["id"] == str(changed_record.document_id)
            for item in hidden_documents.json()["items"]
        )
        assert any(
            item["id"] == str(changed_record.document_id)
            for item in documents_with_archived.json()["items"]
        )
        assert restored.json()["archived_at"] is None
        assert repeated_restore.status_code == 200
        assert any(
            item["id"] == str(changed_record.document_id)
            for item in visible_documents.json()["items"]
        )
        assert lifecycle.json()["document_state"] == "active"
        assert lifecycle.json()["current_version_state"] == "ready_for_indexing"
        lifecycle_event_types = [item["event_type"] for item in lifecycle.json()["events"]]
        assert lifecycle_event_types.count("document_archived") == 1
        assert lifecycle_event_types.count("document_restored") == 1
        assert "version_stored" in lifecycle_event_types
        assert "version_parsing_started" in lifecycle_event_types
        assert "version_classifying" in lifecycle_event_types
        assert "classification_awaiting_review" in lifecycle_event_types
        assert "classification_confirmed" in lifecycle_event_types
        assert lifecycle_event_types.count("current_version_selected") == 2
        assert any(item["id"] == str(failed_job_id) for item in dead_letters.json()["items"])
        assert attempts.json()["items"][0]["status"] == "failed"
        assert attempts.json()["items"][0]["error"]["code"] == "IntegrationFailure"
        assert retried.status_code == 202
        assert retried.json()["status"] == "pending"
        assert retried.json()["max_attempts"] == 2
        assert repeated_retry.status_code == 409
        assert exhausted_response.json()["status"] == "dead_letter"
        assert exhausted_attempts.json()["items"][0]["status"] == "lease_expired"
        assert parse_retried.status_code == 202
        assert restored_import.json()["status"] == "parsing"
        assert restored_import.json()["error"] is None
        assert restored_document.json()["current_version"]["status"] == "parsing"
        assert restored_document.json()["current_version"]["parse_error"] is None

        await outer_transaction.rollback()

    await engine.dispose()
