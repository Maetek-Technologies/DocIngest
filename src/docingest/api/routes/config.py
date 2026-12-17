from fastapi import APIRouter
from pydantic import BaseModel

from docingest.config import settings

router = APIRouter()


class AppConfigResponse(BaseModel):
    graph_rag_enabled: bool


@router.get("/config")
async def get_app_config() -> AppConfigResponse:
    """Feature flags for the web UI. Public: never add secrets here."""
    return AppConfigResponse(graph_rag_enabled=settings.graph_rag_enabled)
