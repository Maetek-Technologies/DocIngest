"""Relationship extraction with an OpenAI-compatible chat model (vLLM, Ollama, OpenRouter).

Settings live in MongoDB (``app_settings`` collection) so admins can change them from the
web UI without restarting workers. The API key is write-only: it is never returned by the API.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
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

# Rate limits, overload and brief outages. Hosted providers such as OpenRouter return these
# routinely under load; retrying beats silently falling back to co-occurrence links.
RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})
BACKOFF_BASE_SECONDS = 2.0
BACKOFF_MAX_SECONDS = 60.0
# Longer Retry-After values (e.g. a daily quota) are not worth waiting for.
MAX_RETRY_AFTER_SECONDS = 300.0
# Patched in tests.
_sleep = asyncio.sleep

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
    # Extra attempts per passage after a rate limit or temporary server error.
    max_retries: int = Field(5, ge=0, le=10)

    @property
    def ready(self) -> bool:
        return self.enabled and bool(self.base_url and self.model)


class RelationshipLLMError(Exception):
    """The model server could not be reached or returned something unusable."""


class RetryableLLMError(RelationshipLLMError):
    """A failure worth retrying: rate limit, overload, or a dropped connection."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Seconds to wait from a Retry-After header (seconds or an HTTP date)."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - (now or datetime.now(UTC))).total_seconds())


def backoff_delay(attempt: int, retry_after: float | None = None) -> float | None:
    """Seconds to wait before retry number ``attempt + 1``, or None to give up.

    Honours the server's Retry-After when given; otherwise exponential backoff with
    jitter, so requests that failed together don't all retry at the same moment.
    """
    if retry_after is not None:
        return retry_after if retry_after <= MAX_RETRY_AFTER_SECONDS else None
    ceiling = min(BACKOFF_MAX_SECONDS, BACKOFF_BASE_SECONDS * 2**attempt)
    return ceiling / 2 + random.uniform(0, ceiling / 2)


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


def _body_error(body: Any) -> dict | None:
    """An error reported inside a 200 response (OpenRouter does this mid-generation)."""
    if not isinstance(body, dict):
        return None
    error = body.get("error")
    if not error:
        choices = body.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            error = choices[0].get("error")
    if not error:
        return None
    return error if isinstance(error, dict) else {"message": str(error)}


async def _post_once(
    client: httpx.AsyncClient, cfg: RelationshipLLMSettings, payload: dict
) -> dict:
    try:
        response = await client.post(
            _url(cfg.base_url, "/chat/completions"),
            json=payload,
            headers=_headers(cfg.api_key),
            timeout=cfg.timeout_seconds,
        )
    except httpx.ReadTimeout as e:
        # The model is slower than the timeout; asking again would just wait again.
        raise RelationshipLLMError(f"Request timed out after {cfg.timeout_seconds}s") from e
    except httpx.TransportError as e:
        raise RetryableLLMError(f"Request failed: {e!r}") from e
    if response.status_code in RETRYABLE_STATUS:
        raise RetryableLLMError(
            f"Server returned {response.status_code}",
            parse_retry_after(response.headers.get("retry-after")),
        )
    if response.is_error:
        raise RelationshipLLMError(
            f"Server returned {response.status_code}: {response.text[:200]}"
        )
    try:
        body = response.json()
    except ValueError as e:
        raise RelationshipLLMError(f"Answer was not JSON: {e}") from e
    error = _body_error(body)
    if error:
        message = f"Server reported an error: {error.get('message') or error}"
        if error.get("code") in RETRYABLE_STATUS:
            raise RetryableLLMError(message)
        raise RelationshipLLMError(message)
    return body


async def _post(
    client: httpx.AsyncClient, cfg: RelationshipLLMSettings, payload: dict, retries: int
) -> dict:
    attempt = 0
    while True:
        try:
            return await _post_once(client, cfg, payload)
        except RetryableLLMError as e:
            delay = backoff_delay(attempt, e.retry_after) if attempt < retries else None
            if delay is None:
                raise RelationshipLLMError(f"{e} (gave up after {attempt + 1} attempts)") from e
            attempt += 1
            log.info(
                "relationship_llm_retry", attempt=attempt, delay=round(delay, 1), error=str(e)
            )
            await _sleep(delay)


async def extract_relationships(
    client: httpx.AsyncClient,
    cfg: RelationshipLLMSettings,
    text: str,
    entity_names: list[str],
    retries: int | None = None,
) -> list[dict]:
    """Ask the model for relationships in one passage. Raises RelationshipLLMError.

    Rate limits and temporary server errors are retried with backoff, ``retries`` times
    (default ``cfg.max_retries``).
    """
    body = await _post(
        client,
        cfg,
        build_request(cfg, text, entity_names),
        cfg.max_retries if retries is None else retries,
    )
    try:
        choice = body["choices"][0]
    except (KeyError, IndexError, TypeError) as e:
        raise RelationshipLLMError(f"Answer was not the expected JSON: {e}") from e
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
