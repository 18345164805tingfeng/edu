import pytest
from httpx import ASGITransport, AsyncClient

from knowledge_core.api.routes import health
from knowledge_core.main import create_app


@pytest.mark.asyncio
async def test_health() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-Id"]


@pytest.mark.asyncio
async def test_request_id_is_preserved() -> None:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health", headers={"X-Request-Id": "test-request"})

    assert response.headers["X-Request-Id"] == "test-request"


@pytest.mark.asyncio
async def test_readiness_reports_dependency_state(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_checks() -> dict[str, bool]:
        return {"database": True, "qdrant": False}

    monkeypatch.setattr(health, "check_dependencies", fake_checks)
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/readiness")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"database": True, "qdrant": False},
    }
