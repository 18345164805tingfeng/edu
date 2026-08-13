from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from knowledge_core.api.dependencies import get_content_store
from knowledge_core.main import create_app
from knowledge_core.storage.content_store import ContentAddressedStore


@pytest.mark.asyncio
async def test_import_requires_idempotency_key(tmp_path: Path) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/imports",
            json={"source": {"type": "local_path", "path": str(tmp_path / "book.pdf")}},
        )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_import_rejects_path_outside_allowlist(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("not allowed", encoding="utf-8")
    store = ContentAddressedStore(tmp_path / "objects", [inbox], 1024)
    app = create_app()
    app.dependency_overrides[get_content_store] = lambda: store
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/imports",
            headers={"Idempotency-Key": "outside-path-test"},
            json={"source": {"type": "local_path", "path": str(outside)}},
        )

    assert response.status_code == 400
    assert "outside configured import roots" in response.json()["detail"]
