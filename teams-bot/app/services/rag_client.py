"""Signed asynchronous HTTP client connecting teams-bot (:3978) to FastAPI RAG (:8000)."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx


def compute_service_signature(
    *,
    secret: str,
    method: str,
    path: str,
    query_string: str = "",
    timestamp: str,
    nonce: str,
    body_bytes: bytes,
    tenant_id: str,
    user_id: str,
    conversation_type: str,
    conversation_id: str,
) -> str:
    """Compute HMAC-SHA256 bound to method, path, query, timestamp, nonce, body, and identity."""
    body_hash = hashlib.sha256(body_bytes).hexdigest()
    canonical = "\n".join(
        [
            method.upper(),
            path,
            query_string,
            timestamp,
            nonce,
            body_hash,
            tenant_id,
            user_id,
            conversation_type,
            conversation_id,
        ]
    )
    return hmac.new(
        secret.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


@dataclass(frozen=True)
class RagClientOutcome:
    """Normalized outcome returned by SarathiRagClient."""

    ok: bool
    error_code: str | None = None
    error_message: str | None = None
    payload: dict[str, Any] | None = None
    latency_ms: float = 0.0


class SarathiRagClient:
    """Async httpx client with signed service auth and bounded async query polling."""

    def __init__(
        self,
        *,
        base_url: str,
        service_id: str,
        service_secret: str,
        poll_interval_seconds: float = 0.4,
        total_timeout_seconds: float = 45.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._service_id = service_id
        self._service_secret = service_secret.strip()
        self._poll_interval = poll_interval_seconds
        self._total_timeout = total_timeout_seconds
        self._transport = transport

    def _signed_headers(
        self,
        *,
        method: str,
        path: str,
        body_bytes: bytes,
        tenant_id: str,
        user_id: str,
        conversation_type: str,
        conversation_id: str,
    ) -> dict[str, str]:
        ts = str(int(time.time()))
        nonce = str(uuid.uuid4())
        clean_path, _, query_string = path.partition("?")
        sig = compute_service_signature(
            secret=self._service_secret,
            method=method,
            path=clean_path,
            query_string=query_string,
            timestamp=ts,
            nonce=nonce,
            body_bytes=body_bytes,
            tenant_id=tenant_id,
            user_id=user_id,
            conversation_type=conversation_type,
            conversation_id=conversation_id,
        )
        return {
            "Content-Type": "application/json",
            "X-Sarathi-Service-Id": self._service_id,
            "X-Sarathi-Timestamp": ts,
            "X-Sarathi-Nonce": nonce,
            "X-Sarathi-Signature": sig,
            "X-Teams-Tenant-Id": tenant_id,
            "X-Teams-User-Id": user_id,
            "X-Teams-Conversation-Type": conversation_type,
            "X-Teams-Conversation-Id": conversation_id,
        }

    async def query_and_wait(
        self,
        *,
        question: str,
        tenant_id: str,
        user_id: str,
        conversation_type: str,
        conversation_id: str,
    ) -> RagClientOutcome:
        """Submit query via POST /api/v1/teams/query and poll until completion or timeout."""
        if not self._service_secret:
            return RagClientOutcome(
                ok=False,
                error_code="service_unconfigured",
                error_message="Teams-to-RAG service authentication is not configured.",
            )

        t0 = time.perf_counter()
        deadline = t0 + self._total_timeout
        submit_path = "/api/v1/teams/query"
        body_bytes = json.dumps(
            {"question": question, "async_mode": True},
            separators=(",", ":"),
        ).encode("utf-8")

        async with httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(15.0, connect=5.0),
            transport=self._transport,
        ) as client:
            try:
                resp = await client.post(
                    submit_path,
                    content=body_bytes,
                    headers=self._signed_headers(
                        method="POST",
                        path=submit_path,
                        body_bytes=body_bytes,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        conversation_type=conversation_type,
                        conversation_id=conversation_id,
                    ),
                )
            except httpx.RequestError:
                return RagClientOutcome(
                    ok=False,
                    error_code="backend_unavailable",
                    error_message="Sarathi RAG backend is currently unreachable.",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )

            if resp.status_code in {401, 403}:
                return RagClientOutcome(
                    ok=False,
                    error_code="authorization_denied",
                    error_message=(
                        "Access denied: your identity or conversation is not authorized "
                        "for the synthetic pilot workspace."
                    ),
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )
            if resp.status_code == 429:
                return RagClientOutcome(
                    ok=False,
                    error_code="rate_limited",
                    error_message="Another query is currently running. Please retry shortly.",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )
            if resp.status_code >= 500:
                return RagClientOutcome(
                    ok=False,
                    error_code="backend_error",
                    error_message="Sarathi RAG backend is temporarily unavailable.",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )
            if resp.status_code != 200:
                return RagClientOutcome(
                    ok=False,
                    error_code="invalid_response",
                    error_message="Sarathi RAG backend rejected the request.",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )

            try:
                data = resp.json()
            except ValueError:
                return RagClientOutcome(
                    ok=False,
                    error_code="invalid_response",
                    error_message="Received malformed response from Sarathi RAG backend.",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )

            # Immediate synchronous completion (e.g. policy_blocked)
            if "status" in data and "completed" not in data:
                return RagClientOutcome(
                    ok=True,
                    payload=data,
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )

            query_id = data.get("query_id")
            if not query_id:
                return RagClientOutcome(
                    ok=False,
                    error_code="invalid_response",
                    error_message="Missing query identifier from Sarathi RAG backend.",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                )

            # Poll GET /api/v1/teams/queries/{query_id}
            poll_path = f"/api/v1/teams/queries/{query_id}"
            while time.perf_counter() < deadline:
                if data.get("completed") and isinstance(data.get("result"), dict):
                    return RagClientOutcome(
                        ok=True,
                        payload=data["result"],
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )
                await asyncio.sleep(self._poll_interval)
                try:
                    poll_resp = await client.get(
                        poll_path,
                        headers=self._signed_headers(
                            method="GET",
                            path=poll_path,
                            body_bytes=b"",
                            tenant_id=tenant_id,
                            user_id=user_id,
                            conversation_type=conversation_type,
                            conversation_id=conversation_id,
                        ),
                    )
                except httpx.RequestError:
                    return RagClientOutcome(
                        ok=False,
                        error_code="backend_unavailable",
                        error_message="Lost connection to Sarathi RAG backend while polling.",
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )

                if poll_resp.status_code in {401, 403}:
                    return RagClientOutcome(
                        ok=False,
                        error_code="authorization_denied",
                        error_message="Authorization changed while processing your query.",
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )
                if poll_resp.status_code != 200:
                    return RagClientOutcome(
                        ok=False,
                        error_code="backend_error",
                        error_message="Failed while retrieving query status from backend.",
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )
                try:
                    data = poll_resp.json()
                except ValueError:
                    return RagClientOutcome(
                        ok=False,
                        error_code="invalid_response",
                        error_message="Malformed poll response from Sarathi RAG backend.",
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )

            return RagClientOutcome(
                ok=False,
                error_code="timeout",
                error_message="Timed out waiting for Sarathi RAG answer.",
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
