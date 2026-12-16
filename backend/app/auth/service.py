"""Demo principal registry, signed session tokens, and workspace scope resolution."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.entra import JwksCache, record_security_audit_event, resolve_entra_principal
from app.config import Settings, get_settings
from app.storage.ids import deterministic_principal_id
from app.storage.models import AccessScope, Principal, Workspace
from app.storage.rls import set_rls_context

DEMO_WORKSPACES = (
    {"id": "demo-payment", "name": "Payment Platform Demo", "is_synthetic": True},
    {"id": "demo-restricted", "name": "Restricted Security Demo", "is_synthetic": True},
)

DEMO_PRINCIPALS = (
    {
        "username": "demo-analyst",
        "display_name": "Demo Delivery Analyst",
        "workspace_id": "demo-payment",
        "scope_key": "payment-reader",
        "allowed_sources": ["github", "teams", "jira"],
    },
    {
        "username": "demo-sec-lead",
        "display_name": "Demo Security Lead",
        "workspace_id": "demo-restricted",
        "scope_key": "security-reader",
        "allowed_sources": ["github", "teams", "jira"],
    },
)


@dataclass(frozen=True)
class AuthorizedContext:
    """Server-resolved principal and authorized workspace scopes."""

    principal_id: uuid.UUID
    username: str
    workspace_id: str
    scope_keys: tuple[str, ...]
    allowed_sources: tuple[str, ...]


def ensure_demo_seed_data(session: Session) -> None:
    """Idempotently ensure the two synthetic workspaces and demo principals exist."""
    for ws in DEMO_WORKSPACES:
        existing_ws = session.get(Workspace, ws["id"])
        if existing_ws is None:
            session.add(Workspace(**ws))
    session.flush()

    for p in DEMO_PRINCIPALS:
        pid = deterministic_principal_id(p["username"])
        existing_p = session.get(Principal, pid)
        if existing_p is None:
            session.add(
                Principal(
                    id=pid,
                    username=p["username"],
                    display_name=p["display_name"],
                    is_demo=True,
                )
            )
            session.flush()

        existing_scope = session.execute(
            select(AccessScope).where(
                AccessScope.principal_id == pid,
                AccessScope.workspace_id == p["workspace_id"],
                AccessScope.scope_key == p["scope_key"],
            )
        ).scalar_one_or_none()
        if existing_scope is None:
            session.add(
                AccessScope(
                    principal_id=pid,
                    workspace_id=p["workspace_id"],
                    scope_key=p["scope_key"],
                    allowed_sources=p["allowed_sources"],
                )
            )
    session.flush()


def issue_demo_token(username: str, secret: str, ttl_seconds: int = 3600) -> str:
    """Create an HMAC-SHA256 signed demo session token."""
    payload = {
        "sub": username,
        "pid": str(deterministic_principal_id(username)),
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_demo_token(token: str, secret: str) -> tuple[uuid.UUID, str]:
    """Verify HMAC signature and expiry of a demo session token."""
    try:
        b64, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token format"
        ) from exc

    expected = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session token signature"
        )

    try:
        payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(payload["exp"]) < int(time.time()):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Session token expired"
            )
        return uuid.UUID(payload["pid"]), str(payload["sub"])
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed session token"
        ) from exc


def resolve_principal_from_header(
    authorization: Annotated[str | None, Header()] = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,  # type: ignore[assignment]
    request: Request = None,  # type: ignore[assignment]
) -> tuple[uuid.UUID, str]:
    """Extract and validate Bearer token (demo HMAC or Entra JWT depending on AUTH_MODE)."""
    cfg = settings or get_settings()
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer session token"
        )
    token = authorization.removeprefix("Bearer ").strip()
    if cfg.auth_mode == "enterprise":
        if request is None or not hasattr(request.app.state, "session_factory"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Enterprise authentication context unavailable",
            )
        jwks_cache = getattr(request.app.state, "jwks_cache", None)
        if jwks_cache is None:
            jwks_cache = JwksCache(ttl_seconds=cfg.entra_jwks_ttl_seconds)
            request.app.state.jwks_cache = jwks_cache
        session_factory = request.app.state.session_factory
        with session_factory() as session:
            try:
                principal, _claims = resolve_entra_principal(
                    session, cfg, token, jwks_cache=jwks_cache
                )
                session.commit()
                return principal.id, principal.username
            except HTTPException:
                session.commit()
                raise
    return verify_demo_token(token, cfg.demo_session_secret.get_secret_value())


def authorize_workspace_access(
    session: Session,
    principal_id: uuid.UUID,
    username: str,
    workspace_id: str,
    *,
    restricted_scopes: tuple[str, ...] | None = None,
    restricted_sources: tuple[str, ...] | None = None,
) -> AuthorizedContext:
    """Resolve active non-revoked scopes for (principal, workspace) and set RLS context."""
    principal = session.execute(
        select(Principal).where(Principal.id == principal_id)
    ).scalar_one_or_none()
    if principal is None or principal.is_disabled:
        record_security_audit_event(
            session,
            event_type="workspace_auth",
            outcome="deny",
            principal_id=principal_id,
            workspace_id=workspace_id,
            reason="disabled_or_missing_principal",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Principal access is disabled",
        )

    scopes = session.execute(
        select(AccessScope).where(
            AccessScope.principal_id == principal_id,
            AccessScope.workspace_id == workspace_id,
            AccessScope.revoked_at.is_(None),
        )
    ).scalars().all()

    if not scopes:
        record_security_audit_event(
            session,
            event_type="workspace_auth",
            outcome="deny",
            principal_id=principal_id,
            workspace_id=workspace_id,
            reason="no_active_workspace_scope",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Principal is not authorized for the requested workspace",
        )

    scope_keys = tuple(sorted({s.scope_key for s in scopes}))
    allowed_sources = tuple(sorted({src for s in scopes for src in s.allowed_sources}))
    if restricted_scopes is not None:
        scope_keys = tuple(sorted(set(scope_keys) & set(restricted_scopes)))
        if not scope_keys:
            record_security_audit_event(
                session,
                event_type="workspace_auth",
                outcome="deny",
                principal_id=principal_id,
                workspace_id=workspace_id,
                reason="shared_audience_scope_intersection_empty",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Shared conversation audience does not permit requested scopes",
            )
    if restricted_sources is not None:
        allowed_sources = tuple(sorted(set(allowed_sources) & set(restricted_sources)))
        if not allowed_sources:
            record_security_audit_event(
                session,
                event_type="workspace_auth",
                outcome="deny",
                principal_id=principal_id,
                workspace_id=workspace_id,
                reason="shared_audience_source_intersection_empty",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Shared conversation audience does not permit requested sources",
            )

    set_rls_context(session, workspace_id, scope_keys)

    return AuthorizedContext(
        principal_id=principal_id,
        username=username,
        workspace_id=workspace_id,
        scope_keys=scope_keys,
        allowed_sources=allowed_sources,
    )


def get_workspace_query_param(
    workspace_id: str = Query(..., min_length=1, max_length=64),
) -> str:
    """Validate workspace_id query parameter."""
    return workspace_id
