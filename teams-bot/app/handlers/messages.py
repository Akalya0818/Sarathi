"""Message activity handler with validation, deduplication, and authenticated RAG replies."""

from __future__ import annotations

import logging
import time

from microsoft_teams.api import (
    MessageActivity,
    MessageActivityInput,
    TypingActivityInput,
)
from microsoft_teams.apps import ActivityContext

from app.config import TeamsBotSettings
from app.formatters.teams_response import format_error_reply, format_rag_reply
from app.security.activity_validation import (
    is_authorized_tenant,
    is_trusted_service_url,
    validate_and_extract_message,
)
from app.services.activity_deduplication import ActivityDeduplicator
from app.services.rag_client import SarathiRagClient

logger = logging.getLogger("sarathi.teams_bot")


def format_echo_reply(clean_question: str) -> str:
    """Format the fallback echo-bot response when RAG integration is disabled."""
    return (
        f"I received your question: {clean_question}\n\n"
        "Sarathi Teams bot is running. RAG integration is not enabled yet."
    )


async def handle_message_activity(
    ctx: ActivityContext[MessageActivity],
    *,
    settings: TeamsBotSettings,
    deduplicator: ActivityDeduplicator,
    rag_client: SarathiRagClient | None = None,
) -> str | None:
    """Validate, deduplicate, query RAG backend, and reply in the Teams thread."""
    t0 = time.perf_counter()
    activity = ctx.activity
    validated = validate_and_extract_message(
        activity,
        configured_bot_id=settings.teams_bot_id,
        max_message_chars=settings.max_message_chars,
    )

    if validated.outcome in {"ignore_bot", "ignore_no_mention"}:
        logger.info(
            "activity_ignored outcome=%s scope=%s activity_id=%s",
            validated.outcome,
            validated.conversation_scope,
            validated.activity_id,
        )
        return None

    if validated.outcome == "unsupported_scope":
        logger.warning(
            "activity_rejected outcome=unsupported_scope scope=%s activity_id=%s",
            validated.conversation_scope,
            validated.activity_id,
        )
        return None

    if validated.outcome == "malformed":
        logger.warning("activity_rejected outcome=malformed")
        return None

    if settings.teams_app_mode == "production":
        if not is_authorized_tenant(validated.tenant_id, settings.allowed_tenants()):
            logger.warning(
                "activity_rejected outcome=unauthorized_tenant activity_id=%s",
                validated.activity_id,
            )
            return None
        if not is_trusted_service_url(
            getattr(activity, "service_url", None),
            settings.allowed_service_url_suffixes(),
        ):
            logger.warning(
                "activity_rejected outcome=untrusted_service_url activity_id=%s",
                validated.activity_id,
            )
            return None

    is_new = deduplicator.check_and_mark(
        tenant_id=validated.tenant_id,
        conversation_id=validated.conversation_id,
        activity_id=validated.activity_id,
    )
    if not is_new:
        logger.info(
            "activity_duplicate_skipped scope=%s activity_id=%s",
            validated.conversation_scope,
            validated.activity_id,
        )
        return None

    if validated.outcome == "oversized":
        reply_text = (
            f"Your message exceeds the {settings.max_message_chars}-character limit. "
            "Please ask a shorter question."
        )
        reply_payload: str | MessageActivityInput = reply_text
    elif validated.outcome == "empty_question":
        reply_text = (
            "Please include a question after mentioning @Sarathi "
            "(for example: @Sarathi What is the status of PAY-104?)."
        )
        reply_payload = reply_text
    elif rag_client is not None and settings.rag_integration_enabled:
        try:
            await ctx.send(TypingActivityInput())
        except Exception:
            pass

        outcome = await rag_client.query_and_wait(
            question=validated.clean_question,
            tenant_id=validated.tenant_id,
            user_id=validated.user_id,
            conversation_type=validated.conversation_scope,
            conversation_id=validated.conversation_id,
        )
        if outcome.ok and outcome.payload is not None:
            reply_text, card = format_rag_reply(outcome.payload)
        else:
            reply_text, card = format_error_reply(
                outcome.error_message or "Unable to complete request."
            )
        reply_payload = MessageActivityInput().add_card(card)
    else:
        reply_text = format_echo_reply(validated.clean_question)
        reply_payload = reply_text

    try:
        await ctx.reply(reply_payload)
    except Exception as exc:
        logger.error(
            "reply_delivery_failed scope=%s activity_id=%s error_type=%s",
            validated.conversation_scope,
            validated.activity_id,
            type(exc).__name__,
        )
        return None

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    logger.info(
        "activity_replied outcome=%s scope=%s activity_id=%s latency_ms=%.2f",
        validated.outcome,
        validated.conversation_scope,
        validated.activity_id,
        elapsed_ms,
    )
    return reply_text
