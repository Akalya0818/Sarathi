"""Module 14 mandatory tests for SarathiRagClient, Adaptive Card formatting, and error paths."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from microsoft_teams.api import Account, ConversationAccount, MentionEntity, MessageActivity

from app.config import TeamsBotSettings
from app.formatters.teams_response import format_rag_reply
from app.handlers.messages import handle_message_activity
from app.services.activity_deduplication import ActivityDeduplicator
from app.services.rag_client import SarathiRagClient


@pytest.mark.unit
def test_adaptive_card_formatting_and_localhost_url_redaction() -> None:
    """Verify Adaptive Card schema validation, sections, citations, and no localhost URLs."""
    payload = {
        "status": "answered",
        "route": "cross_source",
        "claims": [
            {"kind": "fact", "text": "QA sign-off is required.", "evidence_ids": ["E1"]},
            {"kind": "reported", "text": "Sandbox keys are missing.", "evidence_ids": ["E2"]},
            {
                "kind": "inference",
                "text": "Friday release is at risk.",
                "evidence_ids": ["E1", "E2"],
            },
        ],
        "proposed_actions": ["Confirm sandbox ETA with Kavita Rao."],
        "limitations": ["Synthetic fixtures only."],
        "citations": [
            {
                "id": "E1",
                "source_type": "github",
                "title": "Payment Release Plan",
                "origin_url": "http://127.0.0.1:8000/api/v1/evidence/123",
                "source_locator": {"path": "docs/payment-release.md"},
            },
            {
                "id": "E2",
                "source_type": "teams",
                "title": "#payment-release-standup",
                "origin_url": "https://teams.microsoft.com/l/message/abc",
                "source_locator": {"channel": "#payment-release-standup"},
            },
        ],
    }
    text, card = format_rag_reply(payload)
    dumped = card.model_dump(by_alias=True, exclude_none=True)
    assert dumped["type"] == "AdaptiveCard"
    assert "127.0.0.1" not in text
    assert "127.0.0.1" not in json.dumps(dumped)
    assert "https://teams.microsoft.com/l/message/abc" in text
    assert "Recorded Facts" in text
    assert "Reported Statements" in text
    assert "Inferred Delivery Risks" in text
    assert "Proposed Human Actions" in text
    assert "%" not in text  # No fake confidence percentages


@pytest.mark.unit
def test_rag_client_polling_timeout_quota_malformed_and_unavailable() -> None:
    """Verify async submit+poll, backend unreachable, timeout, quota_exhausted, malformed JSON."""
    # 1. Successful submit -> poll(in_progress) -> poll(completed)
    polls = 0

    def _ok_handler(request: httpx.Request) -> httpx.Response:
        nonlocal polls
        assert request.headers["X-Sarathi-Service-Id"] == "sarathi-teams-bot"
        assert "X-Sarathi-Signature" in request.headers
        if request.url.path == "/api/v1/teams/query":
            return httpx.Response(
                200, json={"query_id": "q-1", "stage": "retrieving", "completed": False}
            )
        polls += 1
        if polls == 1:
            return httpx.Response(
                200, json={"query_id": "q-1", "stage": "generating", "completed": False}
            )
        return httpx.Response(
            200,
            json={
                "query_id": "q-1",
                "stage": "completed",
                "completed": True,
                "result": {
                    "status": "answered",
                    "route": "cross_source",
                    "claims": [],
                    "citations": [],
                },
            },
        )

    client_ok = SarathiRagClient(
        base_url="http://127.0.0.1:8000",
        service_id="sarathi-teams-bot",
        service_secret="secret-1",
        poll_interval_seconds=0.01,
        total_timeout_seconds=2.0,
        transport=httpx.MockTransport(_ok_handler),
    )
    out_ok = asyncio.run(
        client_ok.query_and_wait(
            question="Why is PAY-104 at risk?",
            tenant_id="t1",
            user_id="playground-user",
            conversation_type="personal",
            conversation_id="c1",
        )
    )
    assert out_ok.ok is True
    assert out_ok.payload is not None and out_ok.payload["status"] == "answered"

    # 2. Backend unavailable
    def _down_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client_down = SarathiRagClient(
        base_url="http://127.0.0.1:8000",
        service_id="sarathi-teams-bot",
        service_secret="secret-1",
        transport=httpx.MockTransport(_down_handler),
    )
    out_down = asyncio.run(
        client_down.query_and_wait(
            question="hi",
            tenant_id="t1",
            user_id="playground-user",
            conversation_type="personal",
            conversation_id="c1",
        )
    )
    assert out_down.ok is False and out_down.error_code == "backend_unavailable"

    # 3. Malformed JSON
    client_bad = SarathiRagClient(
        base_url="http://127.0.0.1:8000",
        service_id="sarathi-teams-bot",
        service_secret="secret-1",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="not-json")),
    )
    out_bad = asyncio.run(
        client_bad.query_and_wait(
            question="hi",
            tenant_id="t1",
            user_id="playground-user",
            conversation_type="personal",
            conversation_id="c1",
        )
    )
    assert out_bad.ok is False and out_bad.error_code == "invalid_response"

    # 4. Polling timeout
    client_to = SarathiRagClient(
        base_url="http://127.0.0.1:8000",
        service_id="sarathi-teams-bot",
        service_secret="secret-1",
        poll_interval_seconds=0.05,
        total_timeout_seconds=0.06,
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                json={"query_id": "q-2", "stage": "generating", "completed": False},
            )
        ),
    )
    out_to = asyncio.run(
        client_to.query_and_wait(
            question="hi",
            tenant_id="t1",
            user_id="playground-user",
            conversation_type="personal",
            conversation_id="c1",
        )
    )
    assert out_to.ok is False and out_to.error_code == "timeout"


@pytest.mark.unit
def test_handler_with_rag_client_deduplication_and_quota_reply() -> None:
    """Verify duplicate query suppression and quota_exhausted user-friendly reply."""
    cfg = TeamsBotSettings(
        teams_app_mode="local_playground",
        teams_allow_unauthenticated_playground=True,
        teams_bot_id="28:sarathi-bot-id",
    )
    dedup = ActivityDeduplicator(max_entries=16, ttl_seconds=60)
    calls = 0

    def _quota_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "query_id": "q-quota",
                "status": "quota_exhausted",
                "stage": "completed",
                "route": "cross_source",
                "claims": [],
                "citations": [],
                "limitations": ["Gemini free-tier quota exceeded."],
            },
        )

    rag_client = SarathiRagClient(
        base_url="http://127.0.0.1:8000",
        service_id="sarathi-teams-bot",
        service_secret="secret-1",
        transport=httpx.MockTransport(_quota_handler),
    )
    ctx = MagicMock()
    ctx.activity = MessageActivity(
        id="act-rag-dup",
        text="<at>Sarathi</at> Why is PAY-104 at risk?",
        from_=Account(id="playground-user", name="Alex", role="user"),
        conversation=ConversationAccount(
            id="playground-channel", conversation_type="channel", tenant_id="t1"
        ),
        recipient=Account(id="28:sarathi-bot-id", name="Sarathi"),
        entities=[
            MentionEntity(
                mentioned=Account(id="28:sarathi-bot-id", name="Sarathi"),
                text="<at>Sarathi</at>",
            )
        ],
    )
    ctx.send = AsyncMock()
    ctx.reply = AsyncMock()

    out1 = asyncio.run(
        handle_message_activity(ctx, settings=cfg, deduplicator=dedup, rag_client=rag_client)
    )
    assert out1 is not None and "quota" in out1.lower()
    assert calls == 1 and ctx.reply.await_count == 1

    # Duplicate activity must NOT re-query backend or send second reply
    out2 = asyncio.run(
        handle_message_activity(ctx, settings=cfg, deduplicator=dedup, rag_client=rag_client)
    )
    assert out2 is None and calls == 1 and ctx.reply.await_count == 1
