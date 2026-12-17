"""Relationship extraction with an OpenAI-compatible chat model (vLLM, Ollama, OpenRouter).

Settings live in MongoDB (``app_settings`` collection) so admins can change them from the
web UI without restarting workers. The API key is write-only: it is never returned by the API.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from urllib.parse import urlparse

import httpx
import structlog
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

log = structlog.get_logger()

SETTINGS_ID = "relationship_extraction"
MAX_RELATION_CHARS = 60
MAX_RELATION_WORDS = 8
# Share of the evidence's words that must appear in the passage. Models often shorten
# quotes ("RSA" for "RSA encryption"), so an exact substring check rejects good answers.
MIN_EVIDENCE_OVERLAP = 0.8

SYSTEM_PROMPT = (
    "You extract relationships for a knowledge graph. Use only the entities in the list, "
    "spelled exactly as listed. Include a relationship only if the passage states or clearly "
    "implies it. relation: a short lowercase verb phrase (e.g. 'develops', 'competes with', "
    "'is located in'). evidence: the exact words from the passage that support it. "
    "Return an empty list if there are none."
)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "relationships": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "relation": {"type": "string"},
                    "target": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["source", "relation", "target", "evidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["relationships"],
    "additionalProperties": False,
}


class RelationshipLLMSettings(BaseModel):
    enabled: bool = False
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    thinking: bool = True
    # Merged into every request, after the fields this module sets.
    extra_body: dict[str, Any] = Field(default_factory=dict)
    max_concurrency: int = Field(4, ge=1, le=64)
    timeout_seconds: int = Field(300, ge=10, le=3600)
    max_tokens: int = Field(16000, ge=256, le=200_000)

    @property
    def ready(self) -> bool:
        return self.enabled and bool(self.base_url and self.model)


class RelationshipLLMError(Exception):
    """The model server could not be reached or returned something unusable."""


async def load_settings(db: AsyncIOMotorDatabase) -> RelationshipLLMSettings:
    doc = await db.app_settings.find_one({"_id": SETTINGS_ID}) or {}
    doc.pop("_id", None)
    return RelationshipLLMSettings(**doc)


async def save_settings(db: AsyncIOMotorDatabase, new: RelationshipLLMSettings) -> None:
    await db.app_settings.replace_one(
        {"_id": SETTINGS_ID}, new.model_dump(), upsert=True
    )


def is_openrouter(base_url: str) -> bool:
    host = urlparse(base_url).hostname or ""
    return host == "openrouter.ai" or host.endswith(".openrouter.ai")


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def _url(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + path


def build_request(cfg: RelationshipLLMSettings, text: str, entity_names: list[str]) -> dict:
    body: dict[str, Any] = {
        "model": cfg.model,
        "temperature": 0,
        "max_tokens": cfg.max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": "Entities:\n"
                + "\n".join(f"- {name}" for name in entity_names)
                + f"\n\nPassage:\n{text}",
            },
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "relationships", "strict": True, "schema": RESPONSE_SCHEMA},
        },
    }
    # Servers spell the thinking switch differently.
    if is_openrouter(cfg.base_url):
        body["reasoning"] = {"enabled": cfg.thinking}
        # Only route to providers that honour the JSON schema.
        body["provider"] = {"require_parameters": True}
    else:
        # vLLM and SGLang pass this to the chat template (Qwen, DeepSeek and others).
        body["chat_template_kwargs"] = {"enable_thinking": cfg.thinking}
    body.update(cfg.extra_body)
    return body


async def list_models(
    base_url: str, api_key: str = "", client: httpx.AsyncClient | None = None
) -> list[str]:
    """Return the model IDs a server offers, sorted."""
    if not base_url.startswith(("http://", "https://")):
        raise RelationshipLLMError("The server address must start with http:// or https://")
    own = client is None
    client = client or httpx.AsyncClient(timeout=20)
    try:
        response = await client.get(_url(base_url, "/models"), headers=_headers(api_key))
        response.raise_for_status()
        data = response.json().get("data", [])
    except (httpx.HTTPError, ValueError, AttributeError) as e:
        raise RelationshipLLMError(f"Could not list models: {e}") from e
    finally:
        if own:
            await client.aclose()
    return sorted({m["id"] for m in data if isinstance(m, dict) and m.get("id")})


def _words(value: str) -> list[str]:
    return re.findall(r"\w+", value.lower())


def _supported(evidence: str, text: str) -> bool:
    words = _words(evidence)
    if not words:
        return False
    passage = set(_words(text))
    return sum(w in passage for w in words) / len(words) >= MIN_EVIDENCE_OVERLAP


def validate(raw: list[dict], text: str, entity_names: list[str]) -> list[dict]:
    """Keep relationships between two different listed entities, with plausible evidence."""
    by_lower = {name.lower(): name for name in entity_names}
    seen: set[tuple[str, str, str]] = set()
    kept: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        source = by_lower.get(str(item.get("source", "")).strip().lower())
        target = by_lower.get(str(item.get("target", "")).strip().lower())
        relation = " ".join(str(item.get("relation", "")).lower().replace("_", " ").split())
        evidence = " ".join(str(item.get("evidence", "")).split())
        if not source or not target or source == target or not relation:
            continue
        if len(relation) > MAX_RELATION_CHARS or len(relation.split()) > MAX_RELATION_WORDS:
            continue
        if not _supported(evidence, text):
            continue
        key = (source, relation, target)
        if key in seen:
            continue
        seen.add(key)
        kept.append({
            "source": source,
            "target": target,
            "relation_type": relation,
            "description": evidence[:300],
        })
    return kept


async def extract_relationships(
    client: httpx.AsyncClient,
    cfg: RelationshipLLMSettings,
    text: str,
    entity_names: list[str],
) -> list[dict]:
    """Ask the model for relationships in one passage. Raises RelationshipLLMError."""
    try:
        response = await client.post(
            _url(cfg.base_url, "/chat/completions"),
            json=build_request(cfg, text, entity_names),
            headers=_headers(cfg.api_key),
            timeout=cfg.timeout_seconds,
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
        raise RelationshipLLMError(f"Request failed: {e}") from e
    if choice.get("finish_reason") not in (None, "stop"):
        raise RelationshipLLMError(f"Answer was cut off ({choice.get('finish_reason')})")
    try:
        raw = json.loads(choice["message"]["content"])["relationships"]
    except (KeyError, TypeError, ValueError) as e:
        raise RelationshipLLMError(f"Answer was not the expected JSON: {e}") from e
    if not isinstance(raw, list):
        raise RelationshipLLMError("Answer was not the expected JSON")
    return validate(raw, text, entity_names)


async def extract_many(
    cfg: RelationshipLLMSettings, passages: list[tuple[str, list[str]]]
) -> list[list[dict] | None]:
    """Run several passages concurrently. A passage that fails gives ``None``."""
    semaphore = asyncio.Semaphore(cfg.max_concurrency)

    async def one(client: httpx.AsyncClient, text: str, names: list[str]) -> list[dict] | None:
        async with semaphore:
            try:
                return await extract_relationships(client, cfg, text, names)
            except RelationshipLLMError as e:
                log.warning("relationship_llm_failed", error=str(e))
                return None

    async with httpx.AsyncClient() as client:
        return await asyncio.gather(*(one(client, t, n) for t, n in passages))
