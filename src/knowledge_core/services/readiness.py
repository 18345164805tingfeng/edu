from __future__ import annotations

import asyncio

from qdrant_client import AsyncQdrantClient
from sqlalchemy import text

from knowledge_core.config import get_settings
from knowledge_core.db.session import engine


async def _check_database() -> bool:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:  # Dependency health must become a status, not an API exception.
        return False


async def _check_qdrant() -> bool:
    client = AsyncQdrantClient(url=get_settings().qdrant_url, timeout=2)
    try:
        await client.get_collections()
        return True
    except Exception:  # Dependency health must become a status, not an API exception.
        return False
    finally:
        await client.close()


async def check_dependencies() -> dict[str, bool]:
    database, qdrant = await asyncio.gather(_check_database(), _check_qdrant())
    return {"database": database, "qdrant": qdrant}
