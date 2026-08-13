from fastapi import APIRouter

from knowledge_core.api.routes import documents, health, imports, jobs, taxonomy

api_router = APIRouter()
api_router.include_router(health.router, tags=["system"])
api_router.include_router(imports.router, tags=["imports"])
api_router.include_router(jobs.router, tags=["jobs"])
api_router.include_router(documents.router, tags=["documents"])
api_router.include_router(taxonomy.router, tags=["taxonomy"])
