from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from knowledge_core.config import get_settings
from knowledge_core.db.session import get_session
from knowledge_core.storage.content_store import ContentAddressedStore


def get_content_store() -> ContentAddressedStore:
    settings = get_settings()
    return ContentAddressedStore(
        originals_dir=settings.originals_dir,
        import_roots=settings.import_roots,
        max_size_bytes=settings.max_import_size_bytes,
    )


SessionDep = Annotated[AsyncSession, Depends(get_session)]
ContentStoreDep = Annotated[ContentAddressedStore, Depends(get_content_store)]
