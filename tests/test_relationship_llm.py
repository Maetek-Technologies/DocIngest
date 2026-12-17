"""Tests for AI relationship extraction, its settings and its fallback."""

import json
import os
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient

from docingest.api.routes import graph_settings as routes
from docingest.config import settings
from docingest.services import relationship_llm as llm
from docingest.services.entity_extraction import CO_OCCURS, cooccurrence_relationships
from docingest.services.relationship_llm import RelationshipLLMSettings
from docingest.workers import graph_builder

TEST_DB_NAME = "docingest_test_relationship_llm"
MONGO_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
ADMIN = {"user_id": "u", "username": "admin", "role": "admin"}
TEXT = "Shor's algorithm can break RSA encryption. Google invested in Anthropic."
NAMES = ["Anthropic", "Google", "RSA", "Shor"]
VLLM = RelationshipLLMSettings(enabled=True, base_url="http://llm:8000/v1", model="m")


def _answer(relationships, finish="stop"):
    content = json.dumps({"relationships": relationships})
    return {"choices": [{"finish_reason": finish, "message": {"content": content}}]}


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture()
async def db(monkeypatch):
    monkeypatch.setattr(settings, "graph_rag_enabled", True)
    client = AsyncIOMotorClient(MONGO_URI)
    database = client[TEST_DB_NAME]

    async def get_db():
        return database

    monkeypatch.setattr(routes, "get_db", get_db)
    yield database
    await client.drop_database(TEST_DB_NAME)
    client.close()


# --- Requests -------------------------------------------------------------


def test_thinking_switch_follows_the_server():
    vllm = llm.build_request(VLLM, TEXT, NAMES)
    assert vllm["chat_template_kwargs"] == {"enable_thinking": True}
    assert "reasoning" not in vllm

    router = VLLM.model_copy(update={"base_url": "https://openrouter.ai/api/v1", "thinking": False})
    body = llm.build_request(router, TEXT, NAMES)
    assert body["reasoning"] == {"enabled": False}
    assert body["provider"] == {"require_parameters": True}
    assert "chat_template_kwargs" not in body
    assert body["response_format"]["type"] == "json_schema"


def test_extra_body_overrides():
    cfg = VLLM.model_copy(update={"extra_body": {"temperature": 0.3, "top_k": 20}})
    body = llm.build_request(cfg, TEXT, NAMES)
    assert (body["temperature"], body["top_k"]) == (0.3, 20)


async def test_list_models_sends_key_and_sorts():
    seen = {}

    def handler(request):
        seen["url"], seen["auth"] = str(request.url), request.headers.get("authorization")
        return httpx.Response(200, json={"data": [{"id": "b"}, {"id": "a"}, {"id": "a"}, {}]})

    async with _client(handler) as client:
        models = await llm.list_models("http://llm:8000/v1/", "secret", client)
    assert models == ["a", "b"]
    assert seen == {"url": "http://llm:8000/v1/models", "auth": "Bearer secret"}


@pytest.mark.parametrize("response", [httpx.Response(401), httpx.Response(200, text="nope")])
async def test_list_models_errors(response):
    async with _client(lambda request: response) as client:
        with pytest.raises(llm.RelationshipLLMError):
            await llm.list_models("http://llm:8000/v1", "", client)


async def test_list_models_rejects_other_schemes():
    with pytest.raises(llm.RelationshipLLMError):
        await llm.list_models("file:///etc/passwd")


# --- Answers --------------------------------------------------------------


async def test_extract_keeps_only_grounded_relationships():
    raw = [
        {"source": "shor", "relation": "Can_Break", "target": "RSA",
         "evidence": "Shor's algorithm can break RSA"},
        {"source": "Shor", "relation": "can break", "target": "RSA", "evidence": "break RSA"},
        {"source": "Google", "relation": "invested in", "target": "Anthropic",
         "evidence": "Google invested in Anthropic"},
        {"source": "Google", "relation": "owns", "target": "Microsoft", "evidence": "Google"},
        {"source": "Google", "relation": "is", "target": "Google", "evidence": "Google"},
        {"source": "Google", "relation": "x " * 20, "target": "RSA", "evidence": "Google"},
        {"source": "Google", "relation": "acquired", "target": "RSA",
         "evidence": "Google acquired RSA Security last year"},
    ]
    async with _client(lambda request: httpx.Response(200, json=_answer(raw))) as client:
        found = await llm.extract_relationships(client, VLLM, TEXT, NAMES)
    assert [(r["source"], r["relation_type"], r["target"]) for r in found] == [
        ("Shor", "can break", "RSA"),
        ("Google", "invested in", "Anthropic"),
    ]


@pytest.mark.parametrize("response", [
    httpx.Response(200, json=_answer([], finish="length")),
    httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]}),
    httpx.Response(200, json={"choices": [{"message": {"content": '{"relationships": 3}'}}]}),
    httpx.Response(500),
])
async def test_extract_rejects_bad_answers(response):
    async with _client(lambda request: response) as client:
        with pytest.raises(llm.RelationshipLLMError):
            await llm.extract_relationships(client, VLLM, TEXT, NAMES)


# --- Fallback -------------------------------------------------------------


def test_cooccurrence_links_entities_in_the_same_sentence():
    entities = [
        {"name": "Google", "entity_type": "organization", "start_char": 0},
        {"name": "Anthropic", "entity_type": "organization", "start_char": 20},
        {"name": "2024", "entity_type": "date", "start_char": 30},
        {"name": "Claude", "entity_type": "product", "start_char": 50},
    ]
    sentences = [(0, 40, "Google  invested in\nAnthropic in 2024."), (40, 80, "Claude.")]
    assert cooccurrence_relationships(sentences, entities) == [{
        "source": "Anthropic", "target": "Google", "relation_type": CO_OCCURS,
        "description": "Google invested in Anthropic in 2024.",
    }]


def test_cooccurrence_skips_crowded_sentences():
    entities = [
        {"name": f"E{i}", "entity_type": "organization", "start_char": i} for i in range(9)
    ]
    assert cooccurrence_relationships([(0, 50, "x")], entities) == []


def _analysed():
    ents = [{"name": n, "entity_type": "organization"} for n in ("A", "B")]
    fallback = [{"source": "A", "target": "B", "relation_type": CO_OCCURS, "description": ""}]
    return [
        ("one", "c1", ents, fallback),
        ("two", "c2", ents, fallback),
        ("three", "c3", ents[:1], []),
    ]


async def test_collect_uses_fallback_when_disabled(monkeypatch):
    extract = AsyncMock()
    monkeypatch.setattr(graph_builder, "extract_many", extract)
    rels, stats = await graph_builder.collect_relationships(
        None, "d", RelationshipLLMSettings(), _analysed()
    )
    extract.assert_not_called()
    assert [r["chunk_id"] for r in rels] == ["c1", "c2"]
    assert stats == {"llm_passages": 0, "llm_failed": 0}


async def test_collect_prefers_model_and_falls_back_per_passage(monkeypatch):
    model_rel = {"source": "A", "target": "B", "relation_type": "owns", "description": "x"}
    extract = AsyncMock(return_value=[[model_rel], None])
    monkeypatch.setattr(graph_builder, "extract_many", extract)
    rels, stats = await graph_builder.collect_relationships(None, "d", VLLM, _analysed())
    # Only passages with two or more entities go to the model.
    assert [text for text, _ in extract.call_args.args[1]] == ["one", "two"]
    assert [(r["chunk_id"], r["relation_type"]) for r in rels] == [
        ("c1", "owns"), ("c2", CO_OCCURS),
    ]
    assert stats == {"llm_passages": 2, "llm_failed": 1}


# --- Admin routes ---------------------------------------------------------


def _update(**kwargs):
    return routes.RelationshipSettingsUpdate(
        **{"enabled": True, "base_url": "http://llm:8000/v1", "model": "m", **kwargs}
    )


async def test_api_key_is_write_only_and_kept(db):
    saved = await routes.put_relationship_settings(ADMIN, _update(api_key="secret"))
    assert saved.api_key_set and "api_key" not in saved.model_dump()

    await routes.put_relationship_settings(ADMIN, _update(model="other"))
    assert (await llm.load_settings(db)).api_key == "secret"

    # A different server never gets the saved key.
    await routes.put_relationship_settings(ADMIN, _update(base_url="https://openrouter.ai/api/v1"))
    assert (await llm.load_settings(db)).api_key == ""


async def test_settings_validation(db):
    with pytest.raises(HTTPException) as exc:
        await routes.put_relationship_settings(ADMIN, _update(model=""))
    assert exc.value.status_code == 422
    with pytest.raises(HTTPException) as exc:
        await routes.put_relationship_settings(ADMIN, _update(base_url="ftp://x"))
    assert exc.value.status_code == 422
    # Turning it off doesn't need a model.
    saved = await routes.put_relationship_settings(ADMIN, _update(enabled=False, model=""))
    assert not saved.enabled


async def test_models_route_uses_saved_key_only_for_the_same_server(db, monkeypatch):
    await routes.put_relationship_settings(ADMIN, _update(api_key="secret"))
    calls = []

    async def fake_list(base_url, api_key):
        calls.append((base_url, api_key))
        return ["m"]

    monkeypatch.setattr(routes, "list_models", fake_list)
    await routes.get_models(ADMIN, routes.ModelsRequest(base_url="http://llm:8000/v1"))
    await routes.get_models(ADMIN, routes.ModelsRequest(base_url="http://evil:1/v1"))
    assert calls == [("http://llm:8000/v1", "secret"), ("http://evil:1/v1", "")]


async def test_routes_need_graph_features(db, monkeypatch):
    monkeypatch.setattr(settings, "graph_rag_enabled", False)
    with pytest.raises(HTTPException) as exc:
        await routes.get_relationship_settings(ADMIN)
    assert exc.value.status_code == 403
