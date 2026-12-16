"""Module 18C tests: Microsoft Graph Teams channel/reply connector, security, and RAG."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.connectors.base import ConnectorError
from app.connectors.ingestion import run_connector_ingestion
from app.connectors.teams import (
    ClientCredentialsTokenProvider,
    StaticTokenProvider,
    TeamsLiveConnector,
)
from app.generation.evidence_packet import EvidencePacket, EvidencePacketItem
from app.generation.orchestrator import recheck_packet_freshness_and_auth
from app.generation.provenance_guard import (
    ProvenanceGuardError,
    validate_synthetic_provenance_for_gemini,
)
from app.main import create_app
from app.storage.models import Principal, SourceRecord, SourceRevision
from app.storage.rls import set_rls_context

TENANT_ID = "11111111-1111-1111-1111-111111111111"
TEAM_ID = "22222222-2222-2222-2222-222222222222"
CHANNEL_ID = "19:pay-release-channel@thread.tacv2"


def _make_graph_transport(
    *,
    malicious_next_link: str | None = None,
    fail_status: int | None = None,
    rate_limit_once: bool = False,
) -> tuple[httpx.MockTransport, dict[str, int]]:
    calls = {"roots": 0, "replies": 0}

    def _handler(request: httpx.Request) -> httpx.Response:
        if fail_status is not None:
            return httpx.Response(
                fail_status, json={"error": {"code": "InvalidAuthenticationToken"}}
            )

        url_str = str(request.url)
        if "/replies" in request.url.path:
            calls["replies"] += 1
            if "msg-root-2" in request.url.path:
                return httpx.Response(200, json={"value": []})
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "id": "msg-reply-1",
                            "replyToId": "msg-root-1",
                            "createdDateTime": "2026-11-24T09:15:00Z",
                            "lastEditedDateTime": "2026-11-24T09:16:00Z",
                            "deletedDateTime": None,
                            "from": {"user": {"displayName": "Priya Nair (QA)"}},
                            "body": {
                                "content": (
                                    "<p>Integration tests for <b>PAY-104</b> are blocked "
                                    "waiting on sandbox credentials.</p>"
                                )
                            },
                            "webUrl": f"https://teams.microsoft.com/l/message/{CHANNEL_ID}/msg-reply-1",
                        },
                        {
                            "id": "msg-reply-del",
                            "replyToId": "msg-root-1",
                            "createdDateTime": "2026-11-24T09:20:00Z",
                            "deletedDateTime": "2026-11-24T09:21:00Z",
                            "from": {"user": {"displayName": "Aarav Mehta"}},
                            "body": {"content": "<p>Should be masked</p>"},
                        },
                    ]
                },
            )

        if "/messages" in request.url.path:
            calls["roots"] += 1
            if rate_limit_once and calls["roots"] == 1:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "0"},
                    json={"error": {"code": "TooManyRequests"}},
                )
            if "skiptoken=page2" in url_str:
                return httpx.Response(
                    200,
                    json={
                        "value": [
                            {
                                "id": "msg-root-2",
                                "createdDateTime": "2026-11-24T10:00:00Z",
                                "from": {"user": {"displayName": "Kavita Rao (EM)"}},
                                "body": {
                                    "content": "<p>Follow-up sent for PAY-106 credentials.</p>"
                                },
                                "webUrl": f"https://teams.microsoft.com/l/message/{CHANNEL_ID}/msg-root-2",
                            }
                        ]
                    },
                )
            next_link = malicious_next_link or (
                f"https://graph.microsoft.com/v1.0/teams/{TEAM_ID}/channels/{CHANNEL_ID}/messages?$skiptoken=page2"
            )
            return httpx.Response(
                200,
                json={
                    "@odata.nextLink": next_link,
                    "value": [
                        {
                            "id": "msg-root-1",
                            "createdDateTime": "2026-11-24T09:00:00Z",
                            "from": {"user": {"displayName": "Aarav Mehta"}},
                            "body": {"content": "<div>PAY-104 release status update</div>"},
                            "webUrl": f"https://teams.microsoft.com/l/message/{CHANNEL_ID}/msg-root-1",
                        }
                    ],
                },
            )

        return httpx.Response(404, json={})

    return httpx.MockTransport(_handler), calls


def test_teams_graph_pagination_replies_html_deleted_and_allowlists() -> None:
    """Verify Graph v1.0 channel messages, replies, pagination, HTML cleaning, and allowlists."""
    transport, calls = _make_graph_transport(rate_limit_once=True)
    with httpx.Client(transport=transport) as client:
        conn = TeamsLiveConnector(
            token_provider=StaticTokenProvider("graph-bearer-token"),
            allowed_tenant_ids={TENANT_ID},
            allowed_team_ids={TEAM_ID},
            allowed_channel_ids={CHANNEL_ID},
            client=client,
        )
        res = conn.fetch(
            {
                "workspace_id": "demo-payment",
                "access_scope_key": "payment-reader",
                "tenant_id": TENANT_ID,
                "team_id": TEAM_ID,
                "channel_id": CHANNEL_ID,
                "channel_name": "payment-release-standup",
            }
        )
    assert calls["roots"] == 3  # 1x 429 + 2 pages
    assert calls["replies"] == 2
    assert len(res.records) == 1
    rec = res.records[0]
    assert rec.is_synthetic is False  # Mocked Graph must NEVER become trusted synthetic!
    assert rec.origin_url == f"https://teams.microsoft.com/l/message/{CHANNEL_ID}/msg-root-1"
    msgs = rec.raw_payload["normalized_messages"]
    assert len(msgs) == 4  # 2 roots + 2 replies
    assert "[edited]" in rec.normalized_text
    assert "[Message deleted]" in rec.normalized_text
    assert "Should be masked" not in rec.normalized_text
    assert "Integration tests for PAY-104 are blocked" in rec.normalized_text

    # Unauthorized tenant / team / channel rejected fail-closed
    for bad_key, bad_val in [
        ("tenant_id", "99999999-9999-9999-9999-999999999999"),
        ("team_id", "88888888-8888-8888-8888-888888888888"),
        ("channel_id", "19:unrelated-hr-channel@thread.tacv2"),
    ]:
        bad_scope = {
            "workspace_id": "demo-payment",
            "access_scope_key": "payment-reader",
            "tenant_id": TENANT_ID,
            "team_id": TEAM_ID,
            "channel_id": CHANNEL_ID,
            bad_key: bad_val,
        }
        with pytest.raises(ConnectorError, match="Unauthorized"):
            conn.fetch(bad_scope)


def test_teams_graph_malicious_nextlink_and_token_provider() -> None:
    """Reject malicious @odata.nextLink URLs and validate token provider failure handling."""
    for bad_url in [
        "https://evil.example.com/steal-token",
        f"http://graph.microsoft.com/v1.0/teams/{TEAM_ID}/channels/{CHANNEL_ID}/messages",
        "https://graph.microsoft.com/v1.0/users",
    ]:
        t_bad, _ = _make_graph_transport(malicious_next_link=bad_url)
        with httpx.Client(transport=t_bad) as client:
            conn = TeamsLiveConnector(
                token_provider=StaticTokenProvider("tok"),
                allowed_tenant_ids={TENANT_ID},
                allowed_team_ids={TEAM_ID},
                allowed_channel_ids={CHANNEL_ID},
                client=client,
            )
            with pytest.raises(ConnectorError, match="Rejected"):
                conn.fetch(
                    {
                        "workspace_id": "demo-payment",
                        "access_scope_key": "payment-reader",
                        "tenant_id": TENANT_ID,
                        "team_id": TEAM_ID,
                        "channel_id": CHANNEL_ID,
                    }
                )

    with pytest.raises(ConnectorError, match="empty"):
        StaticTokenProvider("").get_token()

    def _tok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "entra-token-123"})

    with httpx.Client(transport=httpx.MockTransport(_tok_handler)) as client:
        tp = ClientCredentialsTokenProvider(
            tenant_id=TENANT_ID, client_id="cid", client_secret="sec", client=client
        )
        assert tp.get_token() == "entra-token-123"


@pytest.mark.integration
def test_teams_graph_failed_scan_rls_stale_and_zero_gemini_calls() -> None:
    """Verify failed Graph scans preserve fixtures, RLS isolates, and Graph data blocks Gemini."""
    settings = get_settings()
    app = create_app(settings)
    SL = sessionmaker(bind=app.state.engine, autoflush=False, expire_on_commit=False)

    # HTTP 401 / 403 / 503 failure must preserve existing Teams fixtures
    for code in (401, 403, 503):
        t_err, _ = _make_graph_transport(fail_status=code)
        with httpx.Client(transport=t_err) as client:
            conn = TeamsLiveConnector(
                token_provider=StaticTokenProvider("bad-tok"),
                allowed_tenant_ids={TENANT_ID},
                allowed_team_ids={TEAM_ID},
                allowed_channel_ids={CHANNEL_ID},
                client=client,
            )
            with pytest.raises(ConnectorError):
                run_connector_ingestion(
                    SL,
                    workspace_id="demo-payment",
                    scope_keys=("payment-reader",),
                    connector=conn,
                    scope={
                        "workspace_id": "demo-payment",
                        "access_scope_key": "payment-reader",
                        "tenant_id": TENANT_ID,
                        "team_id": TEAM_ID,
                        "channel_id": CHANNEL_ID,
                    },
                )

    with SL() as db:
        pid = db.execute(
            select(Principal.id).where(Principal.username == "demo-analyst")
        ).scalar_one()

    with SL() as db:
        with db.begin():
            set_rls_context(db, "demo-payment", ("payment-reader",))
            teams_recs = (
                db.execute(
                    select(SourceRecord).where(
                        SourceRecord.workspace_id == "demo-payment",
                        SourceRecord.source_type == "teams",
                        SourceRecord.is_deleted.is_(False),
                    )
                )
                .scalars()
                .all()
            )
            assert len(teams_recs) == 3

            # Verify live_graph_unverified (is_synthetic=False) blocks Gemini with 0 calls
            rec = teams_recs[0]
            assert rec.current_revision_id is not None
            rev = db.get(SourceRevision, rec.current_revision_id)
            assert rev is not None
            orig_payload = dict(rev.raw_payload)
            rev.raw_payload = {**orig_payload, "is_synthetic": False}
            db.flush()
            pkt = EvidencePacket(
                workspace_id="demo-payment",
                items=(
                    EvidencePacketItem(
                        evidence_id="E1",
                        source_type="teams",
                        record_id=rec.id,
                        revision_id=rev.id,
                        chunk_id=None,
                        project_key="PAY",
                        issue_keys=("PAY-104",),
                        title=rec.title,
                        excerpt="Live company Graph message",
                        timestamp=None,
                        source_locator={"conversation_id": rec.external_id},
                        origin_url=f"https://teams.microsoft.com/l/channel/{CHANNEL_ID}/General",
                        verification_state="live_graph_unverified",
                    ),
                ),
            )
            try:
                with pytest.raises(ProvenanceGuardError, match="Non-synthetic"):
                    validate_synthetic_provenance_for_gemini(
                        db,
                        settings=settings,
                        workspace_id="demo-payment",
                        question=(
                            "What did aarav commit to in teams and what blocker did priya report?"
                        ),
                        packet=pkt,
                    )
                # Stale packet invalidation check on revision bump
                orig_rev_id = rec.current_revision_id
                rec.current_revision_id = uuid.uuid4()
                db.flush()
                still_ok, _ = recheck_packet_freshness_and_auth(
                    db, principal_id=pid, workspace_id="demo-payment", packet=pkt
                )
                assert still_ok is False
                rec.current_revision_id = orig_rev_id
            finally:
                rev.raw_payload = orig_payload
                db.flush()

        # RLS isolation check
        with db.begin():
            set_rls_context(db, "demo-restricted", ("restricted-reader",))
            leaked = (
                db.execute(
                    select(SourceRecord).where(
                        SourceRecord.workspace_id == "demo-payment",
                        SourceRecord.source_type == "teams",
                    )
                )
                .scalars()
                .all()
            )
            assert leaked == []


def test_teams_graph_cross_channel_nextlink_and_edit_delete_revisions() -> None:
    """Verify cross-channel nextLink rejection and edited/deleted message revision diffs."""
    # Cross-channel nextLink must be rejected
    other_channel_next = (
        f"https://graph.microsoft.com/v1.0/teams/{TEAM_ID}/channels/19:other-channel@thread.tacv2/messages?$skiptoken=2"
    )
    t_cross, _ = _make_graph_transport(malicious_next_link=other_channel_next)
    with httpx.Client(transport=t_cross) as client:
        conn = TeamsLiveConnector(
            token_provider=StaticTokenProvider("tok"),
            allowed_tenant_ids={TENANT_ID},
            allowed_team_ids={TEAM_ID},
            allowed_channel_ids={CHANNEL_ID},
            client=client,
        )
        with pytest.raises(ConnectorError, match="Rejected unexpected @odata.nextLink path"):
            conn.fetch(
                {
                    "workspace_id": "demo-payment",
                    "access_scope_key": "payment-reader",
                    "tenant_id": TENANT_ID,
                    "team_id": TEAM_ID,
                    "channel_id": CHANNEL_ID,
                }
            )

    # Edited & deleted message version_hash change verification
    from app.connectors.teams import _normalize_conversation

    base_conv = {
        "conversation_id": "conv-edit-test",
        "channel_name": "payment-release-standup",
        "messages": [
            {
                "message_id": "m1",
                "author": "Aarav Mehta",
                "created_at": "2026-11-24T09:00:00Z",
                "body_html": "<p>Original sensitive text</p>",
            }
        ],
    }
    r1 = _normalize_conversation(
        workspace_id="demo-payment",
        access_scope_key="payment-reader",
        conv=base_conv,
        is_synthetic=False,
    )
    edited_conv = {
        **base_conv,
        "messages": [
            {
                "message_id": "m1",
                "author": "Aarav Mehta",
                "created_at": "2026-11-24T09:00:00Z",
                "edited_at": "2026-11-24T09:05:00Z",
                "body_html": "<p>Edited text</p>",
            }
        ],
    }
    r2 = _normalize_conversation(
        workspace_id="demo-payment",
        access_scope_key="payment-reader",
        conv=edited_conv,
        is_synthetic=False,
    )
    assert r2.version_hash != r1.version_hash
    assert "[edited]" in r2.normalized_text

    deleted_conv = {
        **base_conv,
        "messages": [
            {
                "message_id": "m1",
                "author": "Aarav Mehta",
                "created_at": "2026-11-24T09:00:00Z",
                "is_deleted": True,
                "body_html": "<p>Original sensitive text</p>",
            }
        ],
    }
    r3 = _normalize_conversation(
        workspace_id="demo-payment",
        access_scope_key="payment-reader",
        conv=deleted_conv,
        is_synthetic=False,
    )
    assert r3.version_hash != r2.version_hash
    assert "[Message deleted]" in r3.normalized_text
    assert "Original sensitive text" not in r3.normalized_text
