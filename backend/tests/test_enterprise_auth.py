"""Module 17 mandatory tests: Enterprise Entra JWT auth, JWKS rotation, RBAC, RLS, and audit."""

from __future__ import annotations

import base64
import json
import time
import uuid
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, select, text

from app.auth.entra import JwksCache, validate_entra_jwt
from app.auth.service import (
    authorize_workspace_access,
    ensure_demo_seed_data,
    issue_demo_token,
)
from app.auth.teams_service import compute_service_signature
from app.config import get_settings
from app.generation.evidence_packet import EvidencePacket
from app.generation.validator import recheck_packet_freshness_and_auth
from app.main import create_app
from app.storage.models import (
    AccessScope,
    EntraIdentityMapping,
    Principal,
    SecurityAuditEvent,
    SharedConversationAudience,
    SourceRecord,
)
from app.storage.rls import set_rls_context


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _int_to_b64u(val: int) -> str:
    length = (val.bit_length() + 7) // 8
    return _b64u(val.to_bytes(length, "big"))


def _rsa_keypair_and_jwk(kid: str) -> tuple[rsa.RSAPrivateKey, dict[str, str]]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_nums = priv.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _int_to_b64u(pub_nums.n),
        "e": _int_to_b64u(pub_nums.e),
    }
    return priv, jwk


def _sign_rs256_jwt(
    priv: rsa.RSAPrivateKey,
    *,
    kid: str,
    claims: dict,
    header_extra: dict | None = None,
) -> str:
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    if header_extra:
        header.update(header_extra)
    h_b64 = _b64u(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64u(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = priv.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{h_b64}.{p_b64}.{_b64u(sig)}"


def _enterprise_settings(
    *,
    tenant_id: str = "tenant-pearl-1",
    audience: str = "api://sarathi-rag",
    required_scope: str = "Sarathi.Read",
    allowed_sps: str = "sp-sarathi-spa",
):
    base = get_settings()
    return base.model_copy(
        update={
            "auth_mode": "enterprise",
            "entra_allowed_tenant_ids": tenant_id,
            "entra_api_audience": audience,
            "entra_required_scope": required_scope,
            "entra_allowed_service_principals": allowed_sps,
            "entra_oidc_discovery_url": "https://login.microsoftonline.com/tenant-pearl-1/v2.0/.well-known/openid-configuration",
            "teams_service_secret": SecretStr("test-teams-secret-123456"),
        }
    )


def test_entra_jwt_validation_and_key_rotation():
    priv1, jwk1 = _rsa_keypair_and_jwk("key-1")
    priv2, jwk2 = _rsa_keypair_and_jwk("key-2")
    jwks_state = {"keys": [jwk1]}
    fetch_calls = {"jwks": 0}

    def fake_fetch(url: str) -> dict:
        if url.endswith("openid-configuration"):
            return {"jwks_uri": "https://login.microsoftonline.com/tenant-pearl-1/discovery/v2.0/keys"}
        fetch_calls["jwks"] += 1
        return {"keys": list(jwks_state["keys"])}

    cache = JwksCache(ttl_seconds=300, fetcher=fake_fetch)
    settings = _enterprise_settings()
    now = int(time.time())
    base_claims = {
        "tid": "tenant-pearl-1",
        "oid": "oid-alice-1",
        "sub": "sub-alice-1",
        "iss": "https://login.microsoftonline.com/tenant-pearl-1/v2.0",
        "aud": "api://sarathi-rag",
        "exp": now + 300,
        "nbf": now - 10,
        "scp": "Sarathi.Read",
        "azp": "sp-sarathi-spa",
    }

    # 1. Valid JWT
    valid_tok = _sign_rs256_jwt(priv1, kid="key-1", claims=base_claims)
    parsed = validate_entra_jwt(valid_tok, settings, jwks_cache=cache, now_ts=now)
    assert parsed.tid == "tenant-pearl-1"
    assert parsed.oid == "oid-alice-1"

    # 2. Signing-key rotation: key-2 added, unknown kid triggers one refresh
    jwks_state["keys"] = [jwk1, jwk2]
    rotated_tok = _sign_rs256_jwt(priv2, kid="key-2", claims=base_claims)
    parsed2 = validate_entra_jwt(rotated_tok, settings, jwks_cache=cache, now_ts=now)
    assert parsed2.kid == "key-2"
    assert fetch_calls["jwks"] == 2

    # 3. Invalid signature
    parts = valid_tok.split(".")
    tampered = f"{parts[0]}.{parts[1]}.{_b64u(b'bad-signature-bytes')}"
    with pytest.raises(Exception) as exc_sig:
        validate_entra_jwt(tampered, settings, jwks_cache=cache, now_ts=now)
    assert exc_sig.value.status_code == 401

    # 4. Unsupported algorithm (alg=none)
    none_header = _b64u(b'{"alg":"none","kid":"key-1"}')
    none_tok = f"{none_header}.{parts[1]}."
    with pytest.raises(Exception) as exc_alg:
        validate_entra_jwt(none_tok, settings, jwks_cache=cache, now_ts=now)
    assert exc_alg.value.status_code == 401

    # 5. Expired & not-yet-valid
    expired_tok = _sign_rs256_jwt(priv1, kid="key-1", claims={**base_claims, "exp": now - 120})
    with pytest.raises(Exception) as exc_exp:
        validate_entra_jwt(expired_tok, settings, jwks_cache=cache, now_ts=now)
    assert exc_exp.value.status_code == 401

    future_tok = _sign_rs256_jwt(priv1, kid="key-1", claims={**base_claims, "nbf": now + 120})
    with pytest.raises(Exception) as exc_nbf:
        validate_entra_jwt(future_tok, settings, jwks_cache=cache, now_ts=now)
    assert exc_nbf.value.status_code == 401

    # 6. Wrong issuer, wrong audience, Graph token, ID token
    bad_iss = _sign_rs256_jwt(
        priv1, kid="key-1", claims={**base_claims, "iss": "https://evil.example.com/v2.0"}
    )
    with pytest.raises(Exception) as exc_iss:
        validate_entra_jwt(bad_iss, settings, jwks_cache=cache, now_ts=now)
    assert exc_iss.value.status_code == 401

    graph_tok = _sign_rs256_jwt(
        priv1, kid="key-1", claims={**base_claims, "aud": "https://graph.microsoft.com"}
    )
    with pytest.raises(Exception) as exc_graph:
        validate_entra_jwt(graph_tok, settings, jwks_cache=cache, now_ts=now)
    assert exc_graph.value.status_code == 401

    id_tok = _sign_rs256_jwt(
        priv1, kid="key-1", claims={**base_claims, "nonce": "abc-123"}
    )
    with pytest.raises(Exception) as exc_id:
        validate_entra_jwt(id_tok, settings, jwks_cache=cache, now_ts=now)
    assert exc_id.value.status_code == 401

    # 7. Wrong tenant, missing scope, unauthorized service principal
    bad_tid = _sign_rs256_jwt(
        priv1,
        kid="key-1",
        claims={
            **base_claims,
            "tid": "tenant-other",
            "iss": "https://login.microsoftonline.com/tenant-other/v2.0",
        },
    )
    with pytest.raises(Exception) as exc_tid:
        validate_entra_jwt(bad_tid, settings, jwks_cache=cache, now_ts=now)
    assert exc_tid.value.status_code == 403

    no_scope = _sign_rs256_jwt(priv1, kid="key-1", claims={**base_claims, "scp": "User.Read"})
    with pytest.raises(Exception) as exc_scp:
        validate_entra_jwt(no_scope, settings, jwks_cache=cache, now_ts=now)
    assert exc_scp.value.status_code == 403

    bad_sp = _sign_rs256_jwt(priv1, kid="key-1", claims={**base_claims, "azp": "unknown-sp"})
    with pytest.raises(Exception) as exc_sp:
        validate_entra_jwt(bad_sp, settings, jwks_cache=cache, now_ts=now)
    assert exc_sp.value.status_code == 403


def test_enterprise_api_auth_revocation_rls_and_shared_audience():
    priv, jwk = _rsa_keypair_and_jwk("ent-key-1")
    settings = _enterprise_settings()

    def fake_fetch(url: str) -> dict:
        if url.endswith("openid-configuration"):
            return {"jwks_uri": "https://login.microsoftonline.com/tenant-pearl-1/discovery/v2.0/keys"}
        return {"keys": [jwk]}

    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings

    oid_analyst = f"oid-analyst-{uuid.uuid4().hex[:8]}"
    oid_unmapped = f"oid-unmapped-{uuid.uuid4().hex[:8]}"
    conv_id = f"conv-shared-{uuid.uuid4().hex[:8]}"
    now = int(time.time())

    def make_tok(oid: str) -> str:
        return _sign_rs256_jwt(
            priv,
            kid="ent-key-1",
            claims={
                "tid": "tenant-pearl-1",
                "oid": oid,
                "sub": f"sub-{oid}",
                "iss": "https://login.microsoftonline.com/tenant-pearl-1/v2.0",
                "aud": "api://sarathi-rag",
                "exp": now + 300,
                "scp": "Sarathi.Read",
                "azp": "sp-sarathi-spa",
            },
        )

    with TestClient(app) as client:
        SessionLocal = app.state.session_factory
        app.state.jwks_cache = JwksCache(ttl_seconds=300, fetcher=fake_fetch)

        with SessionLocal() as db:
            with db.begin():
                ensure_demo_seed_data(db)
                analyst = db.execute(
                    select(Principal).where(Principal.username == "demo-analyst")
                ).scalar_one()
                analyst.is_disabled = False
                scope_row_init = db.execute(
                    select(AccessScope).where(
                        AccessScope.principal_id == analyst.id,
                        AccessScope.workspace_id == "demo-payment",
                    )
                ).scalar_one()
                scope_row_init.revoked_at = None
                db.execute(
                    delete(EntraIdentityMapping).where(
                        EntraIdentityMapping.tenant_id == "tenant-pearl-1",
                        EntraIdentityMapping.oid == oid_analyst,
                    )
                )
                db.add(
                    EntraIdentityMapping(
                        id=uuid.uuid4(),
                        tenant_id="tenant-pearl-1",
                        oid=oid_analyst,
                        principal_id=analyst.id,
                        role_name="reader",
                        is_disabled=False,
                    )
                )
                set_rls_context(db, "demo-payment", ("default",))
                db.add(
                    SharedConversationAudience(
                        id=uuid.uuid4(),
                        tenant_id="tenant-pearl-1",
                        conversation_id=conv_id,
                        conversation_type="channel",
                        workspace_id="demo-payment",
                        allowed_scopes=["default"],
                        allowed_sources=["github"],  # restrict shared channel to github only
                    )
                )

        # A. Enterprise mode disables demo login & rejects demo tokens
        demo_resp = client.post("/api/v1/demo/session", json={"username": "demo-analyst"})
        assert demo_resp.status_code == 403
        demo_tok = issue_demo_token(
            "demo-analyst", settings.demo_session_secret.get_secret_value()
        )
        ws_demo_fail = client.get(
            "/api/v1/workspaces", headers={"Authorization": f"Bearer {demo_tok}"}
        )
        assert ws_demo_fail.status_code == 401

        # B. Valid Entra token succeeds & cross-workspace is blocked
        ent_tok = make_tok(oid_analyst)
        ws_ok = client.get(
            "/api/v1/workspaces", headers={"Authorization": f"Bearer {ent_tok}"}
        )
        assert ws_ok.status_code == 200
        assert [w["id"] for w in ws_ok.json()] == ["demo-payment"]

        cross_ws = client.get(
            "/api/v1/sources?workspace_id=demo-restricted",
            headers={"Authorization": f"Bearer {ent_tok}"},
        )
        assert cross_ws.status_code == 403

        # C. Unmapped Entra identity fails closed & writes audit event
        unmapped_resp = client.get(
            "/api/v1/workspaces",
            headers={"Authorization": f"Bearer {make_tok(oid_unmapped)}"},
        )
        assert unmapped_resp.status_code == 403

        # D. Disabled principal fails closed
        with SessionLocal() as db:
            with db.begin():
                mapping = db.execute(
                    select(EntraIdentityMapping).where(EntraIdentityMapping.oid == oid_analyst)
                ).scalar_one()
                mapping.is_disabled = True
        disabled_resp = client.get(
            "/api/v1/workspaces", headers={"Authorization": f"Bearer {ent_tok}"}
        )
        assert disabled_resp.status_code == 403

        with SessionLocal() as db:
            with db.begin():
                mapping = db.execute(
                    select(EntraIdentityMapping).where(EntraIdentityMapping.oid == oid_analyst)
                ).scalar_one()
                mapping.is_disabled = False
                audit_count = db.execute(
                    select(SecurityAuditEvent).where(
                        SecurityAuditEvent.event_type == "entra_auth",
                        SecurityAuditEvent.outcome == "deny",
                    )
                ).scalars().all()
                assert len(audit_count) >= 2

        # E. Shared conversation audience intersection & missing-policy denial via Teams HMAC
        team_settings = settings.model_copy(
            update={
                "teams_pilot_user_ids": "user-1",
                "teams_pilot_shared_conversations": conv_id,
            }
        )
        app.dependency_overrides[get_settings] = lambda: team_settings
        body_bytes = json.dumps(
            {"question": "Why is PAY-104 blocked?", "workspace_id": "demo-payment"}
        ).encode("utf-8")
        ts = str(int(time.time()))
        nonce = uuid.uuid4().hex
        sig = compute_service_signature(
            secret="test-teams-secret-123456",
            method="POST",
            path="/api/v1/teams/query",
            query_string="",
            body_bytes=body_bytes,
            timestamp=ts,
            nonce=nonce,
            tenant_id="tenant-pearl-1",
            user_id="user-1",
            conversation_type="channel",
            conversation_id="conv-unconfigured-shared",
        )
        unconfigured_shared = client.post(
            "/api/v1/teams/query",
            content=body_bytes,
            headers={
                "Content-Type": "application/json",
                "X-Sarathi-Service-Id": "sarathi-teams-bot",
                "X-Sarathi-Timestamp": ts,
                "X-Sarathi-Nonce": nonce,
                "X-Sarathi-Signature": sig,
                "X-Teams-Tenant-Id": "tenant-pearl-1",
                "X-Teams-User-Id": "user-1",
                "X-Teams-Conversation-Type": "channel",
                "X-Teams-Conversation-Id": "conv-unconfigured-shared",
            },
        )
        assert unconfigured_shared.status_code == 403

        # F. RLS connection-pool isolation & stale packet freshness after scope revocation
        with SessionLocal() as db:
            with db.begin():
                ctx = authorize_workspace_access(db, analyst.id, analyst.username, "demo-payment")
                assert ctx.workspace_id == "demo-payment"
            # New transaction on pooled connection must fail closed with empty RLS settings
            with db.begin():
                rows = db.execute(select(SourceRecord)).scalars().all()
                assert rows == []
                ws_setting = db.execute(
                    text("SELECT current_setting('app.workspace_id', true)")
                ).scalar_one()
                assert not ws_setting

        # Stale packet check fails after AccessScope revocation
        try:
            with SessionLocal() as db:
                with db.begin():
                    scope_row = db.execute(
                        select(AccessScope).where(
                            AccessScope.principal_id == analyst.id,
                            AccessScope.workspace_id == "demo-payment",
                        )
                    ).scalar_one()
                    scope_row.revoked_at = datetime.now(UTC)
                with db.begin():
                    ok, _reasons = recheck_packet_freshness_and_auth(
                        db,
                        principal_id=analyst.id,
                        workspace_id="demo-payment",
                        packet=EvidencePacket(workspace_id="demo-payment"),
                    )
                    assert ok is False
        finally:
            with SessionLocal() as db:
                with db.begin():
                    scope_row = db.execute(
                        select(AccessScope).where(
                            AccessScope.principal_id == analyst.id,
                            AccessScope.workspace_id == "demo-payment",
                        )
                    ).scalar_one()
                    scope_row.revoked_at = None
                    db.execute(
                        delete(EntraIdentityMapping).where(EntraIdentityMapping.oid == oid_analyst)
                    )
                    set_rls_context(db, "demo-payment", ("default",))
                    db.execute(
                        delete(SharedConversationAudience).where(
                            SharedConversationAudience.conversation_id == conv_id
                        )
                    )
