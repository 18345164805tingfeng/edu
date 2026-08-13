from fastapi import FastAPI

from knowledge_core import __version__
from knowledge_core.api.middleware import RequestIdMiddleware
from knowledge_core.api.router import api_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="knowledge-core API",
        version=__version__,
        description="Local-first knowledge and learning state service.",
    )
    app.add_middleware(RequestIdMiddleware)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
