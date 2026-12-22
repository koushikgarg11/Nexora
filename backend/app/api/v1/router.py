from fastapi import APIRouter

from app.api.v1.endpoints import (
    agents,
    auth,
    automation,
    bi,
    datasets,
    forecasting,
    health,
    reports,
    settings_llm,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(datasets.router)
api_router.include_router(settings_llm.router)
api_router.include_router(agents.router)
api_router.include_router(forecasting.router)
api_router.include_router(bi.router)
api_router.include_router(automation.router)
api_router.include_router(reports.router)
