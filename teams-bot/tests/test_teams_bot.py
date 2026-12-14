"""Module 13 mandatory tests for the isolated Sarathi Teams bot."""

from __future__ import annotations

import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from microsoft_teams.api import (
    Account,
    ConversationAccount,
    MentionEntity,
    MessageActivity,
)
from pydantic import SecretStr, ValidationError

from app.config import TeamsBotSettings
from app.handlers.messages import handle_message_activity
from app.main import create_teams_bot_app
from app.security.activity_validation import validate_and_extract_message
from app.services.activity_deduplication import ActivityDeduplicator


def _playground_settings(**overrides) -> TeamsBotSettings:
    defaults = {
        "teams_bot_host": "127.0.0.1",
        "teams_bot_port": 3978,
        "teams_app_mode": "local_playground",
        "teams_allow_unauthenticated_playground": True,
        "teams_bot_id": "28:sarathi-bot-id",
        "teams_bot_secret": None,
        "teams_tenant_id": "tenant-1",
    }
    defaults.update(overrides)
    return TeamsBotSettings(**defaults)


def _make_msg(
    *,
    text: str,
    scope: str = "channel",
    activity_id: str = "act-1",
    sender_id: str = "user-1",
    sender_role: str = "user",
    sender_props: dict | None = None,
    entities: list | None = None,
    conv_id: str = "conv-1",
    tenant_id: str = "tenant-1",
) -> MessageActivity:
    return MessageActivity(
        id=activity_id,
        text=text,
        from_=Account(
            id=sender_id,
            name="Employee",
            role=sender_role,
            aad_object_id="aad-emp-1",
            properties=sender_props or {},
        ),
        conversation=ConversationAccount(
            id=conv_id,
            conversation_type=scope,
            tenant_id=tenant_id,
        ),
        recipient=Account(id="28:sarathi-bot-id", name="Sarathi"),
        entities=entities or [],
    )


def _bot_mention(bot_id: str = "28:sarathi-bot-id", name: str = "Sarathi") -> MentionEntity:
    return MentionEntity(
        mentioned=Account(id=bot_id, name=name),
        text=f"<at>{name}</at>",
    )


def _user_mention(uid: str, name: str) -> MentionEntity:
    return MentionEntity(
        mentioned=Account(id=uid, name=name),
        text=f"<at>{name}</at>",
    )


@pytest.mark.unit
def test_python312_sdk_and_zero_gemini_dependency() -> None:
    """Verify Python 3.12+ environment, Teams SDK installed, and zero Gemini/LLM deps."""
    assert sys.version_info >= (3, 12)
    import importlib.metadata as md

    assert md.version("microsoft-teams-apps") == "2.2.0"
    assert md.version("microsoft-teams-api").startswith("2.2.")
    with pytest.raises(md.PackageNotFoundError):
        md.version("google-genai")


@pytest.mark.unit
def test_fail_closed_security_configuration() -> None:
    """Verify production requires credentials and playground mode refuses public host."""
    with pytest.raises(ValidationError):
        TeamsBotSettings(teams_app_mode="production", teams_bot_id="", teams_bot_secret=None)

    with pytest.raises(ValidationError):
        TeamsBotSettings(
            teams_app_mode="production",
            teams_allow_unauthenticated_playground=True,
            teams_bot_id="id",
            teams_bot_secret=SecretStr("sec"),
        )

    with pytest.raises(ValidationError):
        TeamsBotSettings(
            teams_app_mode="local_playground",
            teams_allow_unauthenticated_playground=True,
            teams_bot_host="0.0.0.0",
        )


@pytest.mark.integration
def test_health_endpoints_and_production_auth_rejection() -> None:
    """Verify /health/live, /health/ready, secret masking, and 401 in production mode."""
    prod_cfg = TeamsBotSettings(
        teams_app_mode="production",
        teams_allow_unauthenticated_playground=False,
        teams_bot_id="28:prod-bot-id",
        teams_bot_secret=SecretStr("super-secret-value-never-leak"),
        rag_integration_enabled=False,
    )
    fastapi_app, _, _ = create_teams_bot_app(prod_cfg)
    with TestClient(fastapi_app) as client:
        live = client.get("/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "alive"

        ready = client.get("/health/ready")
        assert ready.status_code == 200
        body = ready.json()
        assert body["auth_enforced"] is True
        assert body["sdk_version"] == "2.2.0"
        assert body["rag_integration_enabled"] is False
        assert "super-secret-value-never-leak" not in ready.text

        # Unauthenticated POST /api/messages must fail closed in production mode
        unauth = client.post("/api/messages", json={"type": "message", "text": "hello"})
        assert unauth.status_code == 401


@pytest.mark.integration
def test_playground_sdk_message_endpoint_and_malformed_activity() -> None:
    """Verify real SDK /api/messages route in local_playground mode & malformed rejection."""
    cfg = _playground_settings()
    fastapi_app, _, _ = create_teams_bot_app(cfg)
    with TestClient(fastapi_app) as client:
        bad = client.post("/api/messages", json={"invalid": "payload"})
        assert bad.status_code in {400, 422, 500}

        unsupported = client.post(
            "/api/messages",
            json={
                "type": "typing",
                "id": "t-1",
                "from": {"id": "user-1"},
                "recipient": {"id": "28:sarathi-bot-id"},
                "conversation": {"id": "conv-1", "conversationType": "personal"},
            },
        )
        assert unsupported.status_code in {200, 202}


@pytest.mark.unit
def test_mention_scopes_html_multiple_mentions_and_bot_loop() -> None:
    """Verify personal, channel, groupChat, other-user preservation, HTML, empty, oversized, bot."""
    bot_id = "28:sarathi-bot-id"

    # 1. Personal message without explicit mention
    v_pers = validate_and_extract_message(
        _make_msg(text="What is the status of PAY-104?", scope="personal"),
        configured_bot_id=bot_id,
    )
    assert v_pers.outcome == "valid"
    assert v_pers.clean_question == "What is the status of PAY-104?"

    # 2. Channel message with structured bot mention
    v_chan = validate_and_extract_message(
        _make_msg(
            text="<at>Sarathi</at> What is the status of PAY-104?",
            scope="channel",
            entities=[_bot_mention()],
        ),
        configured_bot_id=bot_id,
    )
    assert v_chan.outcome == "valid"
    assert v_chan.clean_question == "What is the status of PAY-104?"

    # 3. Channel message with plain-text '@Sarathi' but NO MentionEntity must be ignored
    v_fake = validate_and_extract_message(
        _make_msg(text="@Sarathi What is the status of PAY-104?", scope="channel", entities=[]),
        configured_bot_id=bot_id,
    )
    assert v_fake.outcome == "ignore_no_mention"

    # 4. Group chat with bot mention + other-user mention preserved
    v_grp = validate_and_extract_message(
        _make_msg(
            text="<at>Sarathi</at> check with <at>Priya</at> and <at>Aarav</at> on PAY-104",
            scope="groupChat",
            entities=[
                _bot_mention(),
                _user_mention("user-priya", "Priya"),
                _user_mention("user-aarav", "Aarav"),
            ],
        ),
        configured_bot_id=bot_id,
    )
    assert v_grp.outcome == "valid"
    assert "Sarathi" not in v_grp.clean_question
    assert "@Priya" in v_grp.clean_question
    assert "@Aarav" in v_grp.clean_question

    # 5. HTML message cleaning
    v_html = validate_and_extract_message(
        _make_msg(
            text="<p><at>Sarathi</at> What is <b>PAY-104</b> &amp; risk?</p>",
            scope="channel",
            entities=[_bot_mention()],
        ),
        configured_bot_id=bot_id,
    )
    assert v_html.outcome == "valid"
    assert v_html.clean_question == "What is PAY-104 & risk?"

    # 6. Empty question after stripping mention
    v_empty = validate_and_extract_message(
        _make_msg(text="<at>Sarathi</at>   ", scope="channel", entities=[_bot_mention()]),
        configured_bot_id=bot_id,
    )
    assert v_empty.outcome == "empty_question"

    # 7. Oversized message
    v_big = validate_and_extract_message(
        _make_msg(text="x" * 2500, scope="personal"),
        configured_bot_id=bot_id,
        max_message_chars=2000,
    )
    assert v_big.outcome == "oversized"

    # 8. Bot-to-bot loop prevention
    v_bot = validate_and_extract_message(
        _make_msg(text="Hello", scope="personal", sender_role="bot"),
        configured_bot_id=bot_id,
    )
    assert v_bot.outcome == "ignore_bot"

    # 9. Unsupported conversation scope
    v_unsup = validate_and_extract_message(
        _make_msg(text="Hello", scope="broadcast"),
        configured_bot_id=bot_id,
    )
    assert v_unsup.outcome == "unsupported_scope"


@pytest.mark.unit
def test_handler_echo_deduplication_and_reply_exception_safety() -> None:
    """Verify exact echo output, duplicate activity suppression, and safe reply failure."""
    cfg = _playground_settings()
    dedup = ActivityDeduplicator(max_entries=16, ttl_seconds=60)

    ctx = MagicMock()
    ctx.activity = _make_msg(
        text="<at>Sarathi</at> What is the status of PAY-104?",
        scope="channel",
        activity_id="dup-1",
        entities=[_bot_mention()],
    )
    ctx.reply = AsyncMock()

    out1 = asyncio.run(handle_message_activity(ctx, settings=cfg, deduplicator=dedup))
    assert out1 is not None
    assert "I received your question: What is the status of PAY-104?" in out1
    assert "Sarathi Teams bot is running. RAG integration is not enabled yet." in out1
    assert ctx.reply.await_count == 1

    # Duplicate activity_id must NOT trigger a second reply
    out2 = asyncio.run(handle_message_activity(ctx, settings=cfg, deduplicator=dedup))
    assert out2 is None
    assert ctx.reply.await_count == 1

    # Delivery failure must not crash
    ctx_fail = MagicMock()
    ctx_fail.activity = _make_msg(text="Hi", scope="personal", activity_id="fail-1")
    ctx_fail.reply = AsyncMock(side_effect=RuntimeError("network error"))
    out_fail = asyncio.run(handle_message_activity(ctx_fail, settings=cfg, deduplicator=dedup))
    assert out_fail is None
