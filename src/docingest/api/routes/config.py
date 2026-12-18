from fastapi import APIRouter
from pydantic import BaseModel

from docingest.config import settings
from docingest.version import __version__

router = APIRouter()


class AppConfigResponse(BaseModel):
    graph_rag_enabled: bool
    version: str


@router.get("/config")
async def get_app_config() -> AppConfigResponse:
    """Feature flags and the server version for the web UI. Public: never add secrets here."""
    return AppConfigResponse(graph_rag_enabled=settings.graph_rag_enabled, version=__version__)
