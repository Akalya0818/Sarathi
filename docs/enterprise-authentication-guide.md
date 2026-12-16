# Sarathi Enterprise Authentication & Authorization Guide

## 1. Overview
Sarathi supports two mutually exclusive authentication modes controlled by `AUTH_MODE` in the backend and `VITE_AUTH_MODE` in the frontend:

- **`demo` (default for local development):** Uses signed local demo sessions (`POST /api/v1/demo/session`) for synthetic principals (`demo-analyst`, `demo-restricted`).
- **`enterprise` (production):** Fails closed. `POST /api/v1/demo/session` returns `HTTP 403`, demo session tokens are rejected (`HTTP 401`), and all user API requests require a valid Microsoft Entra RS256 access token issued for the Sarathi API audience (`ENTRA_API_AUDIENCE`).

## 2. Backend Configuration (`.env`)
```env
AUTH_MODE=enterprise
ENTRA_ALLOWED_TENANT_IDS=<company-tenant-uuid>
ENTRA_API_AUDIENCE=api://sarathi-rag
ENTRA_REQUIRED_SCOPE=Sarathi.Read
ENTRA_REQUIRED_ROLE=
ENTRA_ALLOWED_SERVICE_PRINCIPALS=<spa-client-id>,<bot-client-id>
ENTRA_JWKS_TTL_SECONDS=300
ENTRA_OIDC_DISCOVERY_URL=https://login.microsoftonline.com/<company-tenant-uuid>/v2.0/.well-known/openid-configuration
```

### Token Validation Rules (`backend/app/auth/entra.py`)
1. **Algorithm:** Only `RS256` with a `kid` header is permitted (`alg=none` and symmetric algorithms are rejected).
2. **JWKS Caching & Key Rotation:** `JwksCache` caches OIDC discovery and JWKS keys up to `ENTRA_JWKS_TTL_SECONDS` and performs a single automatic refresh when an unknown `kid` is encountered.
3. **Token-Type Rejection:** ID tokens (`nonce` claim or `typ=ID`) and Microsoft Graph tokens (`https://graph.microsoft.com`, `00000003-0000-0000-c000-000000000000`) are rejected.
4. **Claims Enforcement:** Validates `aud`, `iss` (`v2.0` or `sts.windows.net`), `exp`, `nbf`, `tid` allowlist, `scp` / `roles`, and `azp` / `appid` allowlist (mandatory for app-only tokens).
5. **Identity Mapping & Disabled Accounts:** Maps `(tid, oid)` via `entra_identity_mappings` to `principals`. Unmapped or disabled (`principals.is_disabled` or `entra_identity_mappings.is_disabled`) accounts fail closed (`HTTP 403`) and record a `security_audit_events` row without storing raw tokens.

## 3. Shared Teams Channel & Group Chat Audience Policy
For shared Teams conversations (`team`, `channel`, `groupChat`), `shared_conversation_audiences` (RLS-protected by `app.workspace_id`) restricts effective access to the intersection of:
- Requester's active `access_scopes` and `allowed_scopes` on the conversation policy
- Requester's `allowed_sources` and `allowed_sources` on the conversation policy

In `enterprise` mode, shared conversations without an active `shared_conversation_audiences` row fail closed (`HTTP 403`).

## 4. Frontend PKCE Configuration
The React SPA (`frontend/src/auth/entraPkce.ts`) uses Web Crypto OAuth 2.0 Authorization Code + PKCE (`S256`) with **no client secrets**:
```env
VITE_AUTH_MODE=enterprise
VITE_ENTRA_TENANT_ID=<company-tenant-uuid>
VITE_ENTRA_CLIENT_ID=<spa-client-id>
VITE_ENTRA_API_SCOPE=api://sarathi-rag/Sarathi.Read
```

## 5. Live Verification Status
Local RS256 JWKS validation, key rotation, disabled-principal blocking, RLS connection-pool isolation, scope revocation, shared-channel audience intersection, and audit logging are verified with ephemeral RSA-2048 keys. **Live Microsoft-issued Entra token verification remains pending company Entra App Developer permission.**
