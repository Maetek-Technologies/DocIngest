"""Admin settings for AI relationship extraction in the graph worker."""

import time

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from docingest.api.auth import AdminUser
from docingest.config import settings
from docingest.db.mongodb import get_db
from docingest.services.relationship_llm import (
    RelationshipLLMError,
    RelationshipLLMSettings,
    extract_relationships,
    list_models,
    load_settings,
    save_settings,
)

router = APIRouter(prefix="/admin/graph")

SAMPLE_ENTITIES = ["Anthropic", "Claude", "Google", "San Francisco"]
SAMPLE_TEXT = (
    "Anthropic, a company based in San Francisco, develops the Claude family of AI models. "
    "Google has invested in Anthropic."
)


class RelationshipSettingsResponse(BaseModel):
    enabled: bool
    base_url: str
    model: str
    thinking: bool
    extra_body: dict
    max_concurrency: int
    timeout_seconds: int
    max_tokens: int
    max_retries: int
    api_key_set: bool


class RelationshipSettingsUpdate(BaseModel):
    enabled: bool = False
    base_url: str = ""
    model: str = ""
    thinking: bool = True
    extra_body: dict = Field(default_factory=dict)
    max_concurrency: int = Field(4, ge=1, le=64)
    timeout_seconds: int = Field(300, ge=10, le=3600)
    max_tokens: int = Field(16000, ge=256, le=200_000)
    max_retries: int = Field(5, ge=0, le=10)
    # None keeps the saved key, "" removes it.
    api_key: str | None = None


class ModelsRequest(BaseModel):
    base_url: str
    # None uses the saved key, if the address hasn't changed.
    api_key: str | None = None


class ModelsResponse(BaseModel):
    models: list[str]


class TestResponse(BaseModel):
    relationships: list[dict]
    elapsed_ms: int
    sample_text: str


def _require_graph() -> None:
    if not settings.graph_rag_enabled:
        raise HTTPException(status_code=403, detail="Graph RAG is not enabled")


def _to_response(cfg: RelationshipLLMSettings) -> RelationshipSettingsResponse:
    data = cfg.model_dump(exclude={"api_key"})
    return RelationshipSettingsResponse(**data, api_key_set=bool(cfg.api_key))


async def _merge(update: RelationshipSettingsUpdate) -> RelationshipLLMSettings:
    saved = await load_settings(await get_db())
    data = update.model_dump(exclude={"api_key"})
    data["base_url"] = data["base_url"].strip()
    data["model"] = data["model"].strip()
    api_key = saved.api_key if update.api_key is None else update.api_key.strip()
    # Never send a saved key to a different server.
    if update.api_key is None and data["base_url"] != saved.base_url:
        api_key = ""
    return RelationshipLLMSettings(**data, api_key=api_key)


def _check(cfg: RelationshipLLMSettings) -> None:
    if cfg.base_url and not cfg.base_url.startswith(("http://", "https://")):
        raise HTTPException(
            status_code=422, detail="The server address must start with http:// or https://"
        )
    if cfg.enabled and not (cfg.base_url and cfg.model):
        raise HTTPException(
            status_code=422, detail="Choose a server and a model before turning this on"
        )


@router.get("/relationship-extraction")
async def get_relationship_settings(user: AdminUser) -> RelationshipSettingsResponse:
    _require_graph()
    return _to_response(await load_settings(await get_db()))


@router.put("/relationship-extraction")
async def put_relationship_settings(
    user: AdminUser, body: RelationshipSettingsUpdate
) -> RelationshipSettingsResponse:
    _require_graph()
    cfg = await _merge(body)
    _check(cfg)
    await save_settings(await get_db(), cfg)
    return _to_response(cfg)


@router.post("/models")
async def get_models(user: AdminUser, body: ModelsRequest) -> ModelsResponse:
    """List the models a server offers, so the admin can pick one."""
    _require_graph()
    base_url = body.base_url.strip()
    api_key = body.api_key
    if api_key is None:
        saved = await load_settings(await get_db())
        api_key = saved.api_key if saved.base_url == base_url else ""
    try:
        return ModelsResponse(models=await list_models(base_url, api_key))
    except RelationshipLLMError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e


@router.post("/relationship-extraction/test")
async def test_relationship_settings(
    user: AdminUser, body: RelationshipSettingsUpdate
) -> TestResponse:
    """Run the given settings on a short sample passage, without saving them."""
    _require_graph()
    cfg = await _merge(body)
    if not (cfg.base_url and cfg.model):
        raise HTTPException(status_code=422, detail="Choose a server and a model first")
    _check(cfg)
    start = time.monotonic()
    try:
        async with httpx.AsyncClient() as client:
            # No retries: show a rate limit or outage now rather than after minutes of waiting.
            found = await extract_relationships(
                client, cfg, SAMPLE_TEXT, SAMPLE_ENTITIES, retries=0
            )
    except RelationshipLLMError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    return TestResponse(
        relationships=found,
        elapsed_ms=int((time.monotonic() - start) * 1000),
        sample_text=SAMPLE_TEXT,
    )
