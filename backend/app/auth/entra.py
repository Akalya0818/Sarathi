"""Microsoft Entra ID JWT validation, JWKS caching, and identity mapping."""

from __future__ import annotations

import base64
import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.storage.models import EntraIdentityMapping, Principal, SecurityAuditEvent

GRAPH_AUDIENCES = frozenset(
    {
        "https://graph.microsoft.com",
        "https://graph.microsoft.com/",
        "00000003-0000-0000-c000-000000000000",
    }
)


@dataclass(frozen=True)
class EntraClaims:
    """Validated Microsoft Entra access-token claims."""

    tid: str
    oid: str
    sub: str
    iss: str
    aud: str
    exp: int
    nbf: int | None
    scopes: tuple[str, ...]
    roles: tuple[str, ...]
    app_id: str | None
    kid: str


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + pad).encode("ascii"))


def _b64url_int(segment: str) -> int:
    return int.from_bytes(_b64url_decode(segment), byteorder="big")


def _rsa_public_key_from_jwk(jwk: dict[str, Any]) -> rsa.RSAPublicKey:
    if jwk.get("kty") != "RSA" or "n" not in jwk or "e" not in jwk:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported signing key format",
        )
    numbers = rsa.RSAPublicNumbers(e=_b64url_int(jwk["e"]), n=_b64url_int(jwk["n"]))
    return numbers.public_key()


class JwksCache:
    """Bounded TTL cache for OIDC discovery and JWKS signing keys with rotation refresh."""

    def __init__(
        self,
        ttl_seconds: int = 300,
        fetcher: Callable[[str], dict[str, Any]] | None = None,
    ) -> None:
        self._ttl_seconds = max(30, ttl_seconds)
        self._fetcher = fetcher or self._default_fetch
        self._discovery_cache: dict[str, tuple[float, str]] = {}
        self._keys_cache: dict[str, tuple[float, dict[str, dict[str, Any]]]] = {}

    @staticmethod
    def _default_fetch(url: str) -> dict[str, Any]:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.json()

    def resolve_jwks_uri(self, discovery_url: str) -> str:
        now = time.monotonic()
        cached = self._discovery_cache.get(discovery_url)
        if cached and (now - cached[0]) < self._ttl_seconds:
            return cached[1]
        doc = self._fetcher(discovery_url)
        jwks_uri = str(doc.get("jwks_uri", "")).strip()
        if not jwks_uri:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="OIDC discovery document missing jwks_uri",
            )
        self._discovery_cache[discovery_url] = (now, jwks_uri)
        return jwks_uri

    def _load_keys(
        self, jwks_uri: str, *, force_refresh: bool = False
    ) -> dict[str, dict[str, Any]]:
        now = time.monotonic()
        cached = self._keys_cache.get(jwks_uri)
        if not force_refresh and cached and (now - cached[0]) < self._ttl_seconds:
            return cached[1]
        doc = self._fetcher(jwks_uri)
        keys_by_kid: dict[str, dict[str, Any]] = {}
        for item in doc.get("keys", []):
            kid = item.get("kid")
            if isinstance(kid, str) and kid:
                keys_by_kid[kid] = item
        self._keys_cache[jwks_uri] = (now, keys_by_kid)
        return keys_by_kid

    def get_signing_key(self, kid: str, *, discovery_url: str) -> dict[str, Any]:
        """Return JWK for kid, performing a one-shot refresh if key rotated."""
        jwks_uri = self.resolve_jwks_uri(discovery_url)
        keys = self._load_keys(jwks_uri, force_refresh=False)
        if kid in keys:
            return keys[kid]
        keys = self._load_keys(jwks_uri, force_refresh=True)
        if kid in keys:
            return keys[kid]
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unknown JWT signing key",
        )


def record_security_audit_event(
    session: Session,
    *,
    event_type: str,
    outcome: str,
    reason: str,
    principal_id: uuid.UUID | None = None,
    tenant_id: str | None = None,
    workspace_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Persist a structured security audit event (never stores raw tokens or secrets)."""
    safe_details = {
        k: v
        for k, v in (details or {}).items()
        if k.lower() not in {"token", "authorization", "secret", "password", "api_key"}
    }
    session.add(
        SecurityAuditEvent(
            id=uuid.uuid4(),
            event_type=event_type,
            outcome=outcome,
            principal_id=principal_id,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            reason=reason[:256],
            details=safe_details,
        )
    )


def validate_entra_jwt(
    token: str,
    settings: Settings,
    *,
    jwks_cache: JwksCache,
    now_ts: int | None = None,
    clock_skew_seconds: int = 30,
) -> EntraClaims:
    """Validate an Entra RS256 API access token against JWKS, issuer, audience, and tenant."""
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed JWT format",
        )

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        signature = _b64url_decode(sig_b64)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed JWT encoding",
        ) from exc

    if header.get("alg") != "RS256":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported JWT signing algorithm",
        )
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT header missing kid",
        )

    discovery_url = settings.entra_oidc_discovery_url.strip()
    if not discovery_url:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Entra OIDC discovery URL is not configured",
        )

    jwk = jwks_cache.get_signing_key(kid, discovery_url=discovery_url)
    public_key = _rsa_public_key_from_jwk(jwk)
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    try:
        public_key.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid JWT signature",
        ) from exc

    # Reject ID tokens (nonce claim or explicit ID typ) and Graph tokens
    if "nonce" in payload or str(header.get("typ", "")).upper() == "ID":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ID tokens are not accepted as API access tokens",
        )

    aud = payload.get("aud")
    if not isinstance(aud, str) or aud in GRAPH_AUDIENCES or aud != settings.entra_api_audience:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token audience",
        )

    tid = payload.get("tid")
    oid = payload.get("oid")
    sub = payload.get("sub")
    iss = payload.get("iss")
    if not all(isinstance(v, str) and v for v in (tid, oid, sub, iss)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT missing required identity claims",
        )

    allowed_tenants = settings.entra_allowed_tenant_list()
    if not allowed_tenants or tid not in allowed_tenants:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant is not in the Entra allowlist",
        )

    valid_issuers = {
        f"https://login.microsoftonline.com/{tid}/v2.0",
        f"https://sts.windows.net/{tid}/",
    }
    if iss not in valid_issuers:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token issuer",
        )

    current_ts = int(time.time()) if now_ts is None else now_ts
    exp = payload.get("exp")
    if not isinstance(exp, int) or exp + clock_skew_seconds < current_ts:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
        )
    nbf = payload.get("nbf")
    if nbf is not None and (not isinstance(nbf, int) or nbf - clock_skew_seconds > current_ts):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token not yet valid",
        )

    raw_scp = payload.get("scp", "")
    scopes = tuple(s for s in str(raw_scp).split() if s) if isinstance(raw_scp, str) else ()
    raw_roles = payload.get("roles", [])
    roles = tuple(str(r) for r in raw_roles if r) if isinstance(raw_roles, list) else ()

    app_id = payload.get("azp") or payload.get("appid")
    app_id_str = str(app_id) if isinstance(app_id, str) and app_id else None
    allowed_sps = settings.entra_allowed_service_principal_list()
    if app_id_str and allowed_sps and app_id_str not in allowed_sps:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Service principal is not authorized",
        )

    is_app_only = not scopes and (bool(roles) or payload.get("idtyp") == "app")
    if is_app_only:
        if not allowed_sps or not app_id_str or app_id_str not in allowed_sps:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized application service principal",
            )
        required_role = settings.entra_required_role.strip()
        if required_role and required_role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing required application role",
            )
    else:
        required_scope = settings.entra_required_scope.strip()
        if required_scope and required_scope not in scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing required delegated scope",
            )
        required_role = settings.entra_required_role.strip()
        if required_role and required_role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing required user role",
            )

    return EntraClaims(
        tid=tid,
        oid=oid,
        sub=sub,
        iss=iss,
        aud=aud,
        exp=exp,
        nbf=nbf if isinstance(nbf, int) else None,
        scopes=scopes,
        roles=roles,
        app_id=app_id_str,
        kid=kid,
    )


def resolve_entra_principal(
    session: Session,
    settings: Settings,
    token: str,
    *,
    jwks_cache: JwksCache,
) -> tuple[Principal, EntraClaims]:
    """Validate Entra JWT and map (tid, oid) to an enabled local Principal."""
    try:
        claims = validate_entra_jwt(token, settings, jwks_cache=jwks_cache)
    except HTTPException as exc:
        record_security_audit_event(
            session,
            event_type="entra_auth",
            outcome="deny",
            reason=str(exc.detail),
        )
        raise

    row = session.execute(
        select(EntraIdentityMapping, Principal)
        .join(Principal, Principal.id == EntraIdentityMapping.principal_id)
        .where(
            EntraIdentityMapping.tenant_id == claims.tid,
            EntraIdentityMapping.oid == claims.oid,
        )
    ).first()

    if row is None:
        record_security_audit_event(
            session,
            event_type="entra_auth",
            outcome="deny",
            tenant_id=claims.tid,
            reason="unmapped_entra_identity",
            details={"oid": claims.oid},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Entra identity is not mapped to an authorized Sarathi principal",
        )

    mapping, principal = row
    if mapping.is_disabled or principal.is_disabled:
        record_security_audit_event(
            session,
            event_type="entra_auth",
            outcome="deny",
            principal_id=principal.id,
            tenant_id=claims.tid,
            reason="disabled_principal",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Principal access is disabled",
        )

    return principal, claims
