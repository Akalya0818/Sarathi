"""Microsoft Teams JSON & Graph v1.0 read-only ingestion adapters."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote, unquote, urlparse

import httpx

from app.connectors.base import (
    MAX_SOURCE_FILE_BYTES,
    BaseConnector,
    ConnectorError,
    ConnectorResult,
    NormalizedRecordInput,
    request_with_retry,
    safe_read_utf8,
)
from app.normalization.parsers import clean_teams_html, parse_iso_datetime
from app.storage.ids import sha256_text


class GraphTokenProvider(Protocol):
    """Protocol for injectable Microsoft Graph access-token providers."""

    def get_token(self) -> str:
        """Return a valid Bearer access token for Microsoft Graph."""


class StaticTokenProvider:
    """Simple token provider wrapping an already-issued token string."""

    def __init__(self, token: str) -> None:
        self._token = token.strip()

    def get_token(self) -> str:
        if not self._token:
            raise ConnectorError("Microsoft Graph access token is empty")
        return self._token


class ClientCredentialsTokenProvider:
    """OAuth2 client_credentials token provider for Entra app-only Graph access."""

    def __init__(
        self,
        *,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        scope: str = "https://graph.microsoft.com/.default",
        client: httpx.Client | None = None,
    ) -> None:
        self.tenant_id = tenant_id.strip()
        self.client_id = client_id.strip()
        self.client_secret = client_secret.strip()
        self.scope = scope
        self._client = client

    def get_token(self) -> str:
        if not (self.tenant_id and self.client_id and self.client_secret):
            raise ConnectorError("Microsoft Graph client credentials are not configured")
        url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"
        own_client = self._client is None
        client = self._client or httpx.Client(timeout=15.0)
        try:
            resp = client.post(
                url,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "scope": self.scope,
                    "grant_type": "client_credentials",
                },
            )
            if resp.status_code >= 400:
                raise ConnectorError(
                    f"Entra token request failed: HTTP {resp.status_code}"
                )
            token = str(resp.json().get("access_token") or "").strip()
            if not token:
                raise ConnectorError("Entra token response missing access_token")
            return token
        finally:
            if own_client:
                client.close()


def _validate_odata_next_link(
    next_link: str,
    *,
    graph_base_url: str,
    expected_path_prefix: str,
) -> str:
    """Validate @odata.nextLink stays on the expected HTTPS Graph host and path prefix."""
    parsed_next = urlparse(next_link.strip())
    parsed_base = urlparse(graph_base_url.strip())
    if parsed_next.scheme.lower() != "https":
        raise ConnectorError("Rejected non-HTTPS @odata.nextLink pagination URL")
    if parsed_next.netloc.lower() != parsed_base.netloc.lower():
        raise ConnectorError(
            f"Rejected off-domain @odata.nextLink host '{parsed_next.netloc}'"
        )
    if not unquote(parsed_next.path).startswith(unquote(expected_path_prefix)):
        raise ConnectorError(
            f"Rejected unexpected @odata.nextLink path '{parsed_next.path}'"
        )
    return next_link.strip()


def _normalize_conversation(
    *,
    workspace_id: str,
    access_scope_key: str,
    conv: dict[str, Any],
    is_synthetic: bool,
    origin_url: str | None = None,
    provenance_status: str | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> NormalizedRecordInput:
    conv_id = str(conv.get("conversation_id") or "")
    if not conv_id:
        raise ConnectorError("Teams conversation missing conversation_id")

    channel_name = str(conv.get("channel_name") or conv_id)
    project_key = str(conv.get("project_key") or "PAY")
    raw_messages = conv.get("messages")
    if not isinstance(raw_messages, list):
        raise ConnectorError(f"Teams conversation {conv_id} messages must be a list")

    ordered = sorted(raw_messages, key=lambda m: str(m.get("created_at") or ""))
    lines: list[str] = []
    normalized_messages: list[dict[str, Any]] = []

    for msg in ordered:
        msg_id = str(msg.get("message_id") or "")
        if not msg_id:
            raise ConnectorError(f"Teams message in {conv_id} missing message_id")
        is_deleted = bool(msg.get("is_deleted", False))
        cleaned = (
            "[Message deleted]"
            if is_deleted
            else clean_teams_html(str(msg.get("body_html") or msg.get("body") or ""))
        )
        author = str(msg.get("author") or "Unknown")
        created_at = str(msg.get("created_at") or "")
        reply_to = msg.get("reply_to_id")
        edited_at = msg.get("edited_at")

        normalized_messages.append(
            {
                "message_id": msg_id,
                "reply_to_id": reply_to,
                "author": author,
                "created_at": created_at,
                "edited_at": edited_at,
                "is_deleted": is_deleted,
                "text": cleaned,
                "web_url": msg.get("web_url"),
            }
        )
        reply_note = f" (reply to {reply_to})" if reply_to else ""
        edit_note = " [edited]" if edited_at else ""
        lines.append(f"[{created_at}] {author} ({msg_id}{reply_note}){edit_note}: {cleaned}")

    normalized_text = "\n".join(lines)
    latest_time = (
        parse_iso_datetime(str(ordered[-1].get("created_at"))) if ordered else None
    )
    version_hash = sha256_text(
        json.dumps(ordered, sort_keys=True, ensure_ascii=False)
    )

    payload: dict[str, Any] = {
        "conversation_id": conv_id,
        "channel_name": channel_name,
        "messages": ordered,
        "normalized_messages": normalized_messages,
        "is_synthetic": is_synthetic,
    }
    if provenance_status:
        payload["provenance_status"] = provenance_status
    if extra_metadata:
        payload.update(extra_metadata)

    return NormalizedRecordInput(
        workspace_id=workspace_id,
        source_type="teams",
        external_id=conv_id,
        project_key=project_key,
        title=f"Teams #{channel_name}",
        access_scope_key=access_scope_key,
        version_hash=version_hash,
        raw_payload=payload,
        normalized_text=normalized_text,
        origin_url=origin_url,
        event_time=latest_time,
        is_synthetic=is_synthetic,
    )


class TeamsFixtureConnector(BaseConnector):
    """Ingest Microsoft Teams conversations from a structured JSON export."""

    source_type = "teams"
    mode = "fixture"

    def __init__(self, is_builtin_fixture: bool = True, max_bytes: int = MAX_SOURCE_FILE_BYTES):
        self.is_builtin_fixture = is_builtin_fixture
        self.max_bytes = max_bytes

    def fetch(self, scope: dict[str, Any], cursor: str | None = None) -> ConnectorResult:
        """Load conversations.json from scope['file_path']."""
        workspace_id = str(scope["workspace_id"])
        access_scope_key = str(scope["access_scope_key"])
        file_path = Path(scope["file_path"])
        allowed_root = Path(scope.get("allowed_root", file_path.parent))

        raw_str = safe_read_utf8(file_path, allowed_root, max_bytes=self.max_bytes)
        try:
            payload = json.loads(raw_str)
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Malformed Teams JSON in {file_path.name}: {exc}") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("conversations"), list):
            raise ConnectorError("Teams JSON must be an object with a 'conversations' list")

        records = tuple(
            _normalize_conversation(
                workspace_id=workspace_id,
                access_scope_key=access_scope_key,
                conv=conv,
                is_synthetic=self.is_builtin_fixture,
            )
            for conv in payload["conversations"]
        )
        return ConnectorResult(
            records=records,
            next_cursor=None,
            sync_metadata={
                "mode": self.mode,
                "as_of": payload.get("as_of"),
                "conversation_count": len(records),
            },
            authoritative_snapshot=True,
        )


def _graph_item_to_message(
    item: dict[str, Any],
    *,
    reply_to_override: str | None = None,
) -> dict[str, Any]:
    sender = item.get("from") or {}
    user_obj = sender.get("user") or sender.get("application") or {}
    return {
        "message_id": str(item.get("id") or ""),
        "reply_to_id": reply_to_override or item.get("replyToId"),
        "author": user_obj.get("displayName") or "Unknown",
        "created_at": item.get("createdDateTime"),
        "edited_at": item.get("lastEditedDateTime"),
        "is_deleted": item.get("deletedDateTime") is not None,
        "body_html": (item.get("body") or {}).get("content", ""),
        "web_url": item.get("webUrl"),
    }


class TeamsLiveConnector(BaseConnector):
    """Read-only Microsoft Graph v1.0 channel & chat connector (live_unverified)."""

    source_type = "teams"
    mode = "live_unverified"

    def __init__(
        self,
        access_token: str | None = None,
        graph_base_url: str = "https://graph.microsoft.com/v1.0",
        client: httpx.Client | None = None,
        *,
        token_provider: GraphTokenProvider | Callable[[], str] | None = None,
        allowed_tenant_ids: set[str] | None = None,
        allowed_team_ids: set[str] | None = None,
        allowed_channel_ids: set[str] | None = None,
    ):
        self.graph_base_url = graph_base_url.rstrip("/")
        self.access_token = access_token
        self._token_provider = token_provider
        self._client = client
        self.allowed_tenant_ids = {
            t.strip().lower() for t in (allowed_tenant_ids or set()) if t.strip()
        }
        self.allowed_team_ids = {t.strip() for t in (allowed_team_ids or set()) if t.strip()}
        self.allowed_channel_ids = {c.strip() for c in (allowed_channel_ids or set()) if c.strip()}

    def _resolve_headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        tok: str | None = None
        if self._token_provider is not None:
            tok = (
                self._token_provider.get_token()
                if hasattr(self._token_provider, "get_token")
                else self._token_provider()
            )
        elif self.access_token:
            tok = self.access_token
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        return headers

    def _paginate_graph_collection(
        self,
        client: httpx.Client,
        headers: dict[str, str],
        *,
        initial_url: str,
        expected_path_prefix: str,
        params: dict[str, Any] | None = None,
        max_pages: int = 20,
    ) -> tuple[list[dict[str, Any]], str | None]:
        items: list[dict[str, Any]] = []
        next_url: str | None = initial_url
        first = True
        pages = 0
        while next_url and pages < max_pages:
            resp = request_with_retry(
                client,
                "GET",
                next_url,
                headers=headers,
                params=params if first else None,
            )
            first = False
            data = resp.json()
            items.extend(data.get("value") or [])
            raw_next = data.get("@odata.nextLink")
            if raw_next:
                next_url = _validate_odata_next_link(
                    str(raw_next),
                    graph_base_url=self.graph_base_url,
                    expected_path_prefix=expected_path_prefix,
                )
            else:
                next_url = None
            pages += 1
        return items, next_url

    def fetch(self, scope: dict[str, Any], cursor: str | None = None) -> ConnectorResult:
        """Fetch channel messages + replies (or chat_id fallback) from Microsoft Graph v1.0."""
        workspace_id = str(scope["workspace_id"])
        access_scope_key = str(scope["access_scope_key"])
        project_key = str(scope.get("project_key", "PAY"))

        # Channel mode (Module 18C primary) vs legacy chat_id fallback
        if "team_id" in scope or "channel_id" in scope:
            tenant_id = str(scope.get("tenant_id") or "").strip().lower()
            team_id = str(scope.get("team_id") or "").strip()
            channel_id = str(scope.get("channel_id") or "").strip()
            if not (tenant_id and team_id and channel_id):
                raise ConnectorError(
                    "Graph channel sync requires tenant_id, team_id, and channel_id"
                )
            if self.allowed_tenant_ids and tenant_id not in self.allowed_tenant_ids:
                raise ConnectorError(f"Unauthorized Teams tenant_id '{tenant_id}'")
            if self.allowed_team_ids and team_id not in self.allowed_team_ids:
                raise ConnectorError(f"Unauthorized Teams team_id '{team_id}'")
            if self.allowed_channel_ids and channel_id not in self.allowed_channel_ids:
                raise ConnectorError(f"Unauthorized Teams channel_id '{channel_id}'")

            headers = self._resolve_headers()
            base_path = urlparse(self.graph_base_url).path.rstrip("/")
            chan_enc = quote(channel_id, safe="")
            msg_path_prefix = f"{base_path}/teams/{team_id}/channels/{channel_id}/messages"
            msg_path_prefix_enc = f"{base_path}/teams/{team_id}/channels/{chan_enc}/messages"
            initial_url = f"{self.graph_base_url}/teams/{team_id}/channels/{chan_enc}/messages"

            own_client = self._client is None
            client = self._client or httpx.Client(timeout=20.0)
            collected: list[dict[str, Any]] = []
            try:
                roots, next_root = self._paginate_graph_collection(
                    client,
                    headers,
                    initial_url=initial_url,
                    expected_path_prefix=(
                        msg_path_prefix_enc
                        if chan_enc in initial_url
                        else msg_path_prefix
                    ),
                    params={"$top": 50},
                )
                if next_root is not None:
                    raise ConnectorError(
                        "Teams channel pagination exceeded max_pages; refusing partial snapshot"
                    )
                for root in roots:
                    root_msg = _graph_item_to_message(root)
                    collected.append(root_msg)
                    rid = root_msg["message_id"]
                    if rid:
                        replies_url = f"{initial_url}/{rid}/replies"
                        replies, next_rep = self._paginate_graph_collection(
                            client,
                            headers,
                            initial_url=replies_url,
                            expected_path_prefix=urlparse(replies_url).path,
                            params={"$top": 50},
                        )
                        if next_rep is not None:
                            raise ConnectorError(
                                f"Replies pagination exceeded max_pages for message {rid}"
                            )
                        for rep in replies:
                            collected.append(_graph_item_to_message(rep, reply_to_override=rid))
            finally:
                if own_client:
                    client.close()

            first_web_url = next(
                (m.get("web_url") for m in collected if m.get("web_url")),
                f"https://teams.microsoft.com/l/channel/{chan_enc}/General?groupId={team_id}&tenantId={tenant_id}",
            )
            rec = _normalize_conversation(
                workspace_id=workspace_id,
                access_scope_key=access_scope_key,
                conv={
                    "conversation_id": channel_id,
                    "channel_name": scope.get("channel_name", channel_id),
                    "project_key": project_key,
                    "messages": collected,
                },
                is_synthetic=False,
                origin_url=first_web_url,
                provenance_status="live_graph_unverified",
                extra_metadata={
                    "tenant_id": tenant_id,
                    "team_id": team_id,
                    "channel_id": channel_id,
                },
            )
            return ConnectorResult(
                records=(rec,),
                next_cursor=None,
                sync_metadata={
                    "mode": self.mode,
                    "tenant_id": tenant_id,
                    "team_id": team_id,
                    "channel_id": channel_id,
                    "message_count": len(collected),
                },
                authoritative_snapshot=True,
            )

        # Legacy chat_id fallback for existing Module 03 mocked connector tests
        chat_id = str(scope["chat_id"])
        headers = self._resolve_headers()
        own_client = self._client is None
        client = self._client or httpx.Client(timeout=20.0)
        collected = []
        base_path = urlparse(self.graph_base_url).path.rstrip("/")
        expected_prefix = f"{base_path}/chats/{chat_id}/messages"
        next_url: str | None = cursor or f"{self.graph_base_url}/chats/{chat_id}/messages"
        try:
            pages = 0
            while next_url and pages < 20:
                resp = request_with_retry(client, "GET", next_url, headers=headers)
                data = resp.json()
                for item in data.get("value", []):
                    collected.append(_graph_item_to_message(item))
                raw_next = data.get("@odata.nextLink")
                next_url = (
                    _validate_odata_next_link(
                        str(raw_next),
                        graph_base_url=self.graph_base_url,
                        expected_path_prefix=expected_prefix,
                    )
                    if raw_next
                    else None
                )
                pages += 1
        finally:
            if own_client:
                client.close()

        rec = _normalize_conversation(
            workspace_id=workspace_id,
            access_scope_key=access_scope_key,
            conv={
                "conversation_id": chat_id,
                "channel_name": scope.get("channel_name", chat_id),
                "project_key": project_key,
                "messages": collected,
            },
            is_synthetic=False,
            provenance_status="live_graph_unverified",
        )
        return ConnectorResult(
            records=(rec,),
            next_cursor=next_url,
            sync_metadata={"mode": self.mode, "chat_id": chat_id, "message_count": len(collected)},
            authoritative_snapshot=next_url is None,
        )
