"""Activity validation, scope enforcement, HTML cleaning, and bot-only mention stripping."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import urlparse

from microsoft_teams.api import MentionEntity, MessageActivity
from microsoft_teams.api.activities.utils.strip_mentions_text import (
    StripMentionsTextOptions,
    strip_mentions_text,
)

SUPPORTED_SCOPES = {"personal", "channel", "team", "groupchat"}

ValidationOutcome = Literal[
    "valid",
    "ignore_bot",
    "ignore_no_mention",
    "unsupported_scope",
    "empty_question",
    "oversized",
    "malformed",
]


class _HtmlTextExtractor(HTMLParser):
    """Safe stdlib HTML-to-text extractor (preserves @mentions of other users)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._parts: list[str] = []
        self._in_at = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "at":
            self._in_at = True
            self._parts.append("@")
        elif tag.lower() in {"br", "p", "div", "li"}:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "at":
            self._in_at = False
            self._parts.append(" ")
        elif tag.lower() in {"p", "div", "li"}:
            self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def handle_entityref(self, name: str) -> None:
        self._parts.append(html.unescape(f"&{name};"))

    def handle_charref(self, name: str) -> None:
        self._parts.append(html.unescape(f"&#{name};"))

    def get_text(self) -> str:
        raw = "".join(self._parts)
        return re.sub(r"\s+", " ", raw).strip()


def _html_to_plain_text(raw_text: str) -> str:
    if "<" not in raw_text and "&" not in raw_text:
        return re.sub(r"\s+", " ", raw_text).strip()
    extractor = _HtmlTextExtractor()
    extractor.feed(raw_text)
    extractor.close()
    return extractor.get_text()


@dataclass(frozen=True)
class ValidatedMessage:
    """Validated and sanitized Teams message activity."""

    outcome: ValidationOutcome
    tenant_id: str
    conversation_id: str
    conversation_scope: str
    activity_id: str
    user_id: str
    clean_question: str


def _is_bot_sender(activity: MessageActivity, configured_bot_id: str) -> bool:
    sender = getattr(activity, "from_", None)
    if sender is None:
        return False
    role = getattr(sender, "role", None)
    if isinstance(role, str) and role.lower() == "bot":
        return True
    props = getattr(sender, "properties", None) or {}
    if isinstance(props, dict) and props.get("isBot") is True:
        return True
    sender_id = getattr(sender, "id", None) or ""
    if configured_bot_id and sender_id == configured_bot_id:
        return True
    return False


def _find_bot_mention_id(
    activity: MessageActivity,
    *,
    configured_bot_id: str,
) -> str | None:
    """Return the mentioned account ID targeting this bot, or None if not mentioned."""
    entities = getattr(activity, "entities", None) or []
    recipient = getattr(activity, "recipient", None)
    recipient_id = getattr(recipient, "id", None) if recipient else None

    for entity in entities:
        if not isinstance(entity, MentionEntity):
            continue
        mentioned = getattr(entity, "mentioned", None)
        if mentioned is None:
            continue
        mid = getattr(mentioned, "id", None) or ""
        mname = (getattr(mentioned, "name", None) or "").strip().lower()

        if configured_bot_id:
            if mid == configured_bot_id:
                return mid
        elif recipient_id and mid == recipient_id:
            return mid
        elif mname in {"sarathi", "sarathi-bot", "sarathi bot", "bot"}:
            return mid or None

    return None


def validate_and_extract_message(
    activity: MessageActivity,
    *,
    configured_bot_id: str = "",
    max_message_chars: int = 2000,
) -> ValidatedMessage:
    """Validate sender, scope, structured bot mention, size, and extract clean question."""
    conv = getattr(activity, "conversation", None)
    if conv is None or not getattr(conv, "id", None):
        return ValidatedMessage(
            outcome="malformed",
            tenant_id="",
            conversation_id="",
            conversation_scope="",
            activity_id=getattr(activity, "id", None) or "",
            user_id="",
            clean_question="",
        )

    raw_scope = (getattr(conv, "conversation_type", None) or "").strip().lower()
    conv_id = str(conv.id)
    tenant_id = str(getattr(conv, "tenant_id", None) or "")
    activity_id = str(getattr(activity, "id", None) or "")
    sender = getattr(activity, "from_", None)
    user_id = str(getattr(sender, "aad_object_id", None) or getattr(sender, "id", None) or "")

    if _is_bot_sender(activity, configured_bot_id):
        return ValidatedMessage(
            outcome="ignore_bot",
            tenant_id=tenant_id,
            conversation_id=conv_id,
            conversation_scope=raw_scope,
            activity_id=activity_id,
            user_id=user_id,
            clean_question="",
        )

    if raw_scope not in SUPPORTED_SCOPES:
        return ValidatedMessage(
            outcome="unsupported_scope",
            tenant_id=tenant_id,
            conversation_id=conv_id,
            conversation_scope=raw_scope,
            activity_id=activity_id,
            user_id=user_id,
            clean_question="",
        )

    raw_text = getattr(activity, "text", None) or ""
    if len(raw_text) > max_message_chars:
        return ValidatedMessage(
            outcome="oversized",
            tenant_id=tenant_id,
            conversation_id=conv_id,
            conversation_scope=raw_scope,
            activity_id=activity_id,
            user_id=user_id,
            clean_question="",
        )

    bot_mention_id = _find_bot_mention_id(activity, configured_bot_id=configured_bot_id)
    is_shared = raw_scope in {"channel", "team", "groupchat"}
    if is_shared and bot_mention_id is None:
        return ValidatedMessage(
            outcome="ignore_no_mention",
            tenant_id=tenant_id,
            conversation_id=conv_id,
            conversation_scope=raw_scope,
            activity_id=activity_id,
            user_id=user_id,
            clean_question="",
        )

    # Strip ONLY the bot's mention using SDK StripMentionsTextOptions(account_id=...)
    working_text = raw_text
    if bot_mention_id:
        stripped = strip_mentions_text(
            activity, StripMentionsTextOptions(account_id=bot_mention_id)
        )
        if stripped is not None:
            working_text = stripped

    clean_q = _html_to_plain_text(working_text)
    if len(clean_q) > max_message_chars:
        return ValidatedMessage(
            outcome="oversized",
            tenant_id=tenant_id,
            conversation_id=conv_id,
            conversation_scope=raw_scope,
            activity_id=activity_id,
            user_id=user_id,
            clean_question="",
        )

    if not clean_q:
        return ValidatedMessage(
            outcome="empty_question",
            tenant_id=tenant_id,
            conversation_id=conv_id,
            conversation_scope=raw_scope,
            activity_id=activity_id,
            user_id=user_id,
            clean_question="",
        )

    return ValidatedMessage(
        outcome="valid",
        tenant_id=tenant_id,
        conversation_id=conv_id,
        conversation_scope=raw_scope,
        activity_id=activity_id,
        user_id=user_id,
        clean_question=clean_q,
    )


def is_authorized_tenant(tenant_id: str, allowed_tenants: set[str]) -> bool:
    """Verify tenant_id against configured Entra tenant allowlist (fail-closed if set)."""
    if not allowed_tenants:
        return bool(tenant_id.strip())
    return tenant_id.strip().lower() in allowed_tenants


def is_trusted_service_url(
    service_url: str | None,
    allowed_suffixes: tuple[str, ...],
) -> bool:
    """Verify Bot Framework / Teams serviceUrl is HTTPS and on an approved Microsoft domain."""
    if not service_url or not service_url.strip():
        return False
    parsed = urlparse(service_url.strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return False
    return any(
        host == suffix.lstrip(".") or host.endswith(suffix)
        for suffix in allowed_suffixes
    )
