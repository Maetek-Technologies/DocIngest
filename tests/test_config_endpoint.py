"""Tests for the public GET /v1/config endpoint."""

import httpx
import pytest

from docingest.api.app import app
from docingest.config import settings
from docingest.version import __version__


@pytest.mark.parametrize("enabled", [True, False])
async def test_config_is_public_and_reflects_flag(monkeypatch, enabled):
    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(settings, "graph_rag_enabled", enabled)
    # Request logging would otherwise write to the configured MongoDB.
    monkeypatch.setattr("docingest.api.middleware.log_event", _noop)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/v1/config")
    assert resp.status_code == 200
    assert resp.json() == {"graph_rag_enabled": enabled, "version": __version__}
