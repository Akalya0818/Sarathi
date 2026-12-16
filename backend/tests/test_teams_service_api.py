"""Module 14 mandatory tests for signed Teams service auth, pilot mapping, and /teams/query."""

from __future__ import annotations

import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.auth.teams_service import compute_service_signature
from app.config import get_settings
from app.embeddings.provider import BgeSmallOnnxProvider
from app.generation.providers import GenerationOutput
from app.main import create_app
from app.retrieval.reranker import MiniLmOnnxReranker
from app.storage.models import SourceRecord, SourceRevision
from app.storage.rls import set_rls_context


class _StubLlm:
    provider_name = "gemini"
    model_name = "gemini-3.5-flash-lite"

    def __init__(self) -> None:
        self.calls = 0

    def generate_structured(
        self, *, system_prompt: str, user_prompt: str, timeout_seconds: float = 30.0
    ) -> GenerationOutput:
        self.calls += 1
        return GenerationOutput(
            raw_text=json.dumps(
                {
                    "status": "answered",
                    "claims": [
                        {
                            "kind": "fact",
                            "text": "PAY-104 requires QA sign-off.",
                            "evidence_ids": ["E1"],
                        }
                    ],
                    "limitations": [],
                    "proposed_actions": ["Confirm sandbox credentials ETA."],
                }
            ),
            provider=self.provider_name,
            model=self.model_name,
        )


def _signed_headers(
    *,
    secret: str,
    method: str,
    path: str,
    body_bytes: bytes,
    tenant_id: str = "tenant-1",
    user_id: str = "playground-user",
    conv_type: str = "personal",
    conv_id: str = "conv-1",
    ts: str | None = None,
    nonce: str | None = None,
    service_id: str = "sarathi-teams-bot",
) -> dict[str, str]:
    req_ts = ts or str(int(time.time()))
    req_nonce = nonce or str(uuid.uuid4())
    sig = compute_service_signature(
        secret=secret,
        method=method,
        path=path,
        timestamp=req_ts,
        nonce=req_nonce,
        body_bytes=body_bytes,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_type=conv_type,
        conversation_id=conv_id,
    )
    return {
        "Content-Type": "application/json",
        "X-Sarathi-Service-Id": service_id,
        "X-Sarathi-Timestamp": req_ts,
        "X-Sarathi-Nonce": req_nonce,
        "X-Sarathi-Signature": sig,
        "X-Teams-Tenant-Id": tenant_id,
        "X-Teams-User-Id": user_id,
        "X-Teams-Conversation-Type": conv_type,
        "X-Teams-Conversation-Id": conv_id,
    }


@pytest.mark.integration
def test_teams_service_auth_security_and_exact_lookup_bypass() -> None:
    """Verify HMAC auth, replay/expiry/tamper, pilot ACLs, exact lookup, and poll recheck."""
    secret = "test-teams-service-secret-123"
    settings = get_settings().model_copy(
        update={
            "teams_service_secret": SecretStr(secret),
            "teams_pilot_user_ids": "playground-user,pilot-user-2",
        }
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    llm_stub = _StubLlm()
    app.state.embedding_provider = BgeSmallOnnxProvider(model_id=settings.dense_model)
    app.state.reranker = MiniLmOnnxReranker(
        model_id=settings.reranker_model,
        max_length=settings.reranker_max_length,
    )
    app.state.llm_provider = llm_stub
    client = TestClient(app)

    path = "/api/v1/teams/query"
    exact_body = json.dumps(
        {"question": "What is the current status of PAY-104?", "async_mode": True}
    ).encode("utf-8")

    # 1. Missing headers -> 401
    assert client.post(path, content=exact_body).status_code == 401

    # 2. Invalid signature -> 401
    bad_hdrs = _signed_headers(
        secret="wrong-secret", method="POST", path=path, body_bytes=exact_body
    )
    assert client.post(path, content=exact_body, headers=bad_hdrs).status_code == 401

    # 3. Expired timestamp -> 401
    old_ts = str(int(time.time()) - 600)
    exp_hdrs = _signed_headers(
        secret=secret, method="POST", path=path, body_bytes=exact_body, ts=old_ts
    )
    assert client.post(path, content=exact_body, headers=exp_hdrs).status_code == 401

    # 4. Tampered body -> 401
    good_hdrs = _signed_headers(secret=secret, method="POST", path=path, body_bytes=exact_body)
    tampered_body = json.dumps(
        {"question": "What is the current status of PAY-105?", "async_mode": True}
    ).encode("utf-8")
    assert client.post(path, content=tampered_body, headers=good_hdrs).status_code == 401

    # 5. Unknown pilot user -> 403
    unk_hdrs = _signed_headers(
        secret=secret,
        method="POST",
        path=path,
        body_bytes=exact_body,
        user_id="unknown-hacker",
    )
    assert client.post(path, content=exact_body, headers=unk_hdrs).status_code == 403

    # 6. Caller-supplied unauthorized workspace_id -> 403
    ws_body = json.dumps(
        {
            "question": "What is the current status of PAY-104?",
            "workspace_id": "demo-restricted",
            "async_mode": False,
        }
    ).encode("utf-8")
    ws_hdrs = _signed_headers(secret=secret, method="POST", path=path, body_bytes=ws_body)
    assert client.post(path, content=ws_body, headers=ws_hdrs).status_code == 403

    # 7. Unapproved shared channel -> 403
    chan_hdrs = _signed_headers(
        secret=secret,
        method="POST",
        path=path,
        body_bytes=exact_body,
        conv_type="channel",
        conv_id="unapproved-channel-99",
    )
    assert client.post(path, content=exact_body, headers=chan_hdrs).status_code == 403

    # 8. Valid signed exact Jira lookup + replay protection
    nonce = f"nonce-unique-{uuid.uuid4().hex[:8]}"
    valid_hdrs = _signed_headers(
        secret=secret, method="POST", path=path, body_bytes=exact_body, nonce=nonce
    )
    r_ok = client.post(path, content=exact_body, headers=valid_hdrs)
    assert r_ok.status_code == 200
    assert secret not in r_ok.text
    qid = r_ok.json()["query_id"]

    # Replaying same nonce must fail with 401
    assert client.post(path, content=exact_body, headers=valid_hdrs).status_code == 401

    # Query parameter tampering must fail with 401 (signature binds query params)
    tamper_hdrs = _signed_headers(
        secret=secret, method="POST", path=path, body_bytes=exact_body
    )
    tamper_resp = client.post(
        f"{path}?tamper=1", content=exact_body, headers=tamper_hdrs
    )
    assert tamper_resp.status_code == 401

    # Poll until completed (and verify poll replay protection)
    poll_path = f"/api/v1/teams/queries/{qid}"
    last_poll_hdrs = None
    for _ in range(25):
        p_hdrs = _signed_headers(secret=secret, method="GET", path=poll_path, body_bytes=b"")
        last_poll_hdrs = p_hdrs
        p_resp = client.get(poll_path, headers=p_hdrs)
        assert p_resp.status_code == 200
        if p_resp.json()["completed"]:
            res = p_resp.json()["result"]
            assert res["status"] == "answered"
            assert res["route"] == "exact_jira_lookup"
            assert llm_stub.calls == 0  # Exact lookup bypassed LLM!
            break
        time.sleep(0.1)
    else:
        pytest.fail("Exact lookup query did not complete in time")

    assert last_poll_hdrs is not None
    assert client.get(poll_path, headers=last_poll_hdrs).status_code == 401

    # 9. Unsupported free-text question -> policy_blocked, 0 LLM calls
    free_body = json.dumps(
        {"question": "Tell me confidential HR salaries for the company", "async_mode": True}
    ).encode("utf-8")
    free_hdrs = _signed_headers(secret=secret, method="POST", path=path, body_bytes=free_body)
    r_free = client.post(path, content=free_body, headers=free_hdrs)
    assert r_free.status_code == 200
    assert r_free.json()["route"] == "policy_blocked"
    assert llm_stub.calls == 0

    # 10. Approved cross-source query + revision edit during poll -> evidence_changed
    cross_body = json.dumps(
        {
            "question": (
                "Why is PAY-104's Friday release at risk even though Jira says In Progress?"
            ),
            "async_mode": True,
        }
    ).encode("utf-8")
    cross_hdrs = _signed_headers(
        secret=secret,
        method="POST",
        path=path,
        body_bytes=cross_body,
        conv_type="channel",
        conv_id="playground-channel",
    )
    r_cross = client.post(path, content=cross_body, headers=cross_hdrs)
    assert r_cross.status_code == 200
    cross_qid = r_cross.json()["query_id"]

    cross_poll = f"/api/v1/teams/queries/{cross_qid}"
    # Another pilot user or another conversation cannot poll this query_id
    other_user_hdrs = _signed_headers(
        secret=secret,
        method="GET",
        path=cross_poll,
        body_bytes=b"",
        user_id="pilot-user-2",
        conv_type="channel",
        conv_id="playground-channel",
    )
    assert client.get(cross_poll, headers=other_user_hdrs).status_code == 404
    other_conv_hdrs = _signed_headers(
        secret=secret,
        method="GET",
        path=cross_poll,
        body_bytes=b"",
        user_id="playground-user",
        conv_type="personal",
        conv_id="conv-pilot-1",
    )
    assert client.get(cross_poll, headers=other_conv_hdrs).status_code == 404

    cited_rec_id = None
    for _ in range(40):
        p_hdrs = _signed_headers(
            secret=secret,
            method="GET",
            path=cross_poll,
            body_bytes=b"",
            conv_type="channel",
            conv_id="playground-channel",
        )
        p_resp = client.get(cross_poll, headers=p_hdrs)
        assert p_resp.status_code == 200
        if p_resp.json()["completed"]:
            res = p_resp.json()["result"]
            assert res["status"] == "answered"
            assert len(res["citations"]) >= 1
            cited_rec_id = uuid.UUID(res["citations"][0]["record_id"])
            break
        time.sleep(0.15)
    assert cited_rec_id is not None

    # Simulate revision edit on cited record -> next poll must return evidence_changed
    SessionLocal = sessionmaker(bind=app.state.engine, autoflush=False, expire_on_commit=False)
    orig_rev_id = None
    temp_rev_id = uuid.uuid4()
    with SessionLocal() as s:
        with s.begin():
            set_rls_context(s, "demo-payment", ("payment-reader",))
            rec = s.execute(
                select(SourceRecord).where(SourceRecord.id == cited_rec_id)
            ).scalar_one()
            orig_rev_id = rec.current_revision_id
            orig_rev = s.execute(
                select(SourceRevision).where(SourceRevision.id == orig_rev_id)
            ).scalar_one()
            s.add(
                SourceRevision(
                    id=temp_rev_id,
                    workspace_id="demo-payment",
                    record_id=rec.id,
                    revision_number=orig_rev.revision_number + 1,
                    version_hash=f"temp-{temp_rev_id}",
                    content_hash=f"ch-{temp_rev_id}",
                    raw_payload=orig_rev.raw_payload,
                    normalized_text=orig_rev.normalized_text + "\nEdited",
                    is_active=True,
                    is_tombstone=False,
                )
            )
            rec.current_revision_id = temp_rev_id

    try:
        p_hdrs2 = _signed_headers(
            secret=secret,
            method="GET",
            path=cross_poll,
            body_bytes=b"",
            conv_type="channel",
            conv_id="playground-channel",
        )
        p_resp2 = client.get(cross_poll, headers=p_hdrs2)
        assert p_resp2.status_code == 200
        assert p_resp2.json()["result"]["status"] == "evidence_changed"
    finally:
        with SessionLocal() as s:
            with s.begin():
                set_rls_context(s, "demo-payment", ("payment-reader",))
                rec = s.execute(
                    select(SourceRecord).where(SourceRecord.id == cited_rec_id)
                ).scalar_one()
                rec.current_revision_id = orig_rev_id
                tmp_rev = s.execute(
                    select(SourceRevision).where(SourceRevision.id == temp_rev_id)
                ).scalar_one_or_none()
                if tmp_rev is not None:
                    s.delete(tmp_rev)
