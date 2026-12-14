"""Module 15 production auth, tenant/serviceUrl trust, docs disablement, and manifest tests."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.config import TeamsBotSettings
from app.handlers.messages import handle_message_activity
from app.main import create_teams_bot_app
from app.security.activity_validation import is_authorized_tenant, is_trusted_service_url
from app.services.activity_deduplication import ActivityDeduplicator

REPO_ROOT = Path(__file__).resolve().parents[2]


def _prod_settings(**overrides) -> TeamsBotSettings:
    defaults = {
        "teams_app_mode": "production",
        "teams_allow_unauthenticated_playground": False,
        "teams_bot_id": "11111111-1111-1111-1111-111111111111",
        "teams_bot_secret": SecretStr("prod-bot-secret-never-leak"),
        "teams_tenant_id": "22222222-2222-2222-2222-222222222222",
        "rag_integration_enabled": False,
    }
    defaults.update(overrides)
    return TeamsBotSettings(**defaults)


def test_production_forbids_playground_bypass_and_disables_docs() -> None:
    """Production mode must reject Playground bypass and disable /docs & /openapi.json."""
    with pytest.raises(ValidationError):
        _prod_settings(teams_allow_unauthenticated_playground=True)

    app, _, _ = create_teams_bot_app(_prod_settings())
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 200
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_production_rejects_missing_invalid_expired_and_wrong_audience_tokens() -> None:
    """POST /api/messages must reject missing, forged, wrong-audience, and expired JWTs."""
    app, _, _ = create_teams_bot_app(_prod_settings())
    payload = {"type": "message", "text": "What is the current status of PAY-104?"}

    with TestClient(app) as client:
        # 1. Missing Authorization header
        r_missing = client.post("/api/messages", json=payload)
        assert r_missing.status_code == 401

        # 2. Malformed / forged Bearer token
        r_forged = client.post(
            "/api/messages",
            json=payload,
            headers={"Authorization": "Bearer not-a-valid-jwt"},
        )
        assert r_forged.status_code == 401

        # 3. Syntactically valid JWT with wrong audience & expired exp (unsigned/forged sig)
        fake_header = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9"
        # {"aud":"wrong-app-id","exp":1000000000,"iss":"https://api.botframework.com"}
        fake_payload = (
            "eyJhdWQiOiJ3cm9uZy1hcHAtaWQiLCJleHAiOjEwMDAwMDAwMDAsImlzcyI6"
            "Imh0dHBzOi8vYXBpLmJvdGZyYW1ld29yay5jb20ifQ"
        )
        r_wrong_jwt = client.post(
            "/api/messages",
            json=payload,
            headers={"Authorization": f"Bearer {fake_header}.{fake_payload}.ZmFrZXNpZw"},
        )
        assert r_wrong_jwt.status_code == 401


def test_tenant_and_service_url_validation_fail_closed() -> None:
    """Production handler must reject unauthorized tenants and untrusted serviceUrl values."""
    cfg = _prod_settings()
    assert is_authorized_tenant("22222222-2222-2222-2222-222222222222", cfg.allowed_tenants())
    assert not is_authorized_tenant("99999999-9999-9999-9999-999999999999", cfg.allowed_tenants())
    assert not is_authorized_tenant("", cfg.allowed_tenants())

    suffixes = cfg.allowed_service_url_suffixes()
    assert is_trusted_service_url("https://smba.trafficmanager.net/in/", suffixes)
    assert is_trusted_service_url("https://service.botframework.com/", suffixes)
    assert not is_trusted_service_url("http://smba.trafficmanager.net/in/", suffixes)
    assert not is_trusted_service_url("https://localhost:3978/", suffixes)
    assert not is_trusted_service_url("https://127.0.0.1:8000/", suffixes)
    assert not is_trusted_service_url("https://evil.example.com/", suffixes)

    class _CountingRag:
        called = 0

        async def query_and_wait(self, **_kwargs):
            self.called += 1
            raise AssertionError("Should never reach RAG backend")

    class _FakeCtx:
        def __init__(self, activity):
            self.activity = activity
            self.sent = []

        async def send(self, item):
            self.sent.append(item)

    rag = _CountingRag()
    dedup = ActivityDeduplicator()

    async def _run() -> None:
        bad_tenant_act = SimpleNamespace(
            type="message",
            id="act-1",
            text="What is the current status of PAY-104?",
            service_url="https://smba.trafficmanager.net/in/",
            conversation=SimpleNamespace(
                id="conv-1",
                conversation_type="personal",
                tenant_id="99999999-9999-9999-9999-999999999999",
            ),
            from_=SimpleNamespace(id="user-1", role="user", properties={}),
            entities=[],
        )
        ctx1 = _FakeCtx(bad_tenant_act)
        res1 = await handle_message_activity(ctx1, settings=cfg, deduplicator=dedup, rag_client=rag)
        assert res1 is None
        assert rag.called == 0
        assert ctx1.sent == []

        bad_url_act = SimpleNamespace(
            type="message",
            id="act-2",
            text="What is the current status of PAY-104?",
            service_url="https://evil.example.com/",
            conversation=SimpleNamespace(
                id="conv-1",
                conversation_type="personal",
                tenant_id="22222222-2222-2222-2222-222222222222",
            ),
            from_=SimpleNamespace(id="user-1", role="user", properties={}),
            entities=[],
        )
        ctx2 = _FakeCtx(bad_url_act)
        res2 = await handle_message_activity(ctx2, settings=cfg, deduplicator=dedup, rag_client=rag)
        assert res2 is None
        assert rag.called == 0
        assert ctx2.sent == []

    anyio.run(_run)


def test_icons_and_manifest_template_validation() -> None:
    """Verify Teams app icon PNG dimensions/RGBA and manifest v1.19 structure."""
    color_bytes = (REPO_ROOT / "teams-app" / "color.png").read_bytes()
    outline_bytes = (REPO_ROOT / "teams-app" / "outline.png").read_bytes()
    assert color_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert outline_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    cw, ch = struct.unpack(">II", color_bytes[16:24])
    ow, oh = struct.unpack(">II", outline_bytes[16:24])
    assert (cw, ch) == (192, 192)
    assert (ow, oh) == (32, 32)
    assert color_bytes[25] == 6  # RGBA
    assert outline_bytes[25] == 6  # RGBA with transparency

    manifest = json.loads((REPO_ROOT / "teams-app" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifestVersion"] == "1.19"
    assert manifest["version"] == "1.0.0"
    assert manifest["name"]["short"] == "Sarathi"
    assert manifest["bots"][0]["scopes"] == ["personal", "team", "groupChat"]
    assert manifest["permissions"] == []
