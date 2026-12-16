# Module 17 Test Report — Enterprise Identity and Authorization

**Status:** `IMPLEMENTED AND LOCALLY VERIFIED — LIVE ENTRA VERIFICATION PENDING`
**Date:** 2026-12-16
**Branch:** `feature/sarathi-teams-production`

## 1. Implementation Summary
- **Configuration (`backend/app/config.py`, `.env.example`):** Added `auth_mode` (`demo` | `enterprise`), `entra_allowed_tenant_ids`, `entra_api_audience`, `entra_required_scope`, `entra_required_role`, `entra_allowed_service_principals`, `entra_jwks_ttl_seconds`, and `entra_oidc_discovery_url`.
- **Database Schema & Migration (`backend/app/storage/models.py`, `backend/migrations/versions/0004_enterprise_auth_and_audit.py`):**
  - Added `principals.is_disabled` (default `false`).
  - Created `entra_identity_mappings` (`(tenant_id, oid)` unique mapping -> `principals.id`, `role_name`, `is_disabled`).
  - Created `shared_conversation_audiences` with PostgreSQL `ENABLE` & `FORCE ROW LEVEL SECURITY` (`app.workspace_id` + `app.scope_keys`) and `GRANT ... TO sarathi_app`.
  - Created `security_audit_events` for structured allow/deny logging without raw tokens or confidential text.
- **Entra JWT & JWKS Validator (`backend/app/auth/entra.py`):** Implemented RS256 signature verification via `cryptography` (zero new Python dependencies), bounded `JwksCache` with automatic key-rotation refresh, ID/Graph token rejection, issuer/audience/exp/nbf/tenant/scope/service-principal checks, `(tid, oid)` mapping, and disabled-employee enforcement.
- **Fail-Closed Auth & Shared Audience (`backend/app/auth/service.py`, `backend/app/api/routes.py`):**
  - `POST /api/v1/demo/session` returns `403` in `enterprise` mode; demo tokens are rejected (`401`).
  - `authorize_workspace_access` enforces `Principal.is_disabled == false` and intersects `SharedConversationAudience` scopes/sources for shared Teams conversations.
- **Frontend PKCE Prep (`frontend/src/auth/entraPkce.ts`, `frontend/src/App.tsx`):** Added Web Crypto `S256` PKCE authorization URL builder with zero client secrets and fail-closed `enterprise` sign-in UI.

## 2. Module 17 Acceptance Verification (`backend/tests/test_enterprise_auth.py`)
| Scenario | Test / Assertion | Outcome |
|---|---|---|
| Valid Entra RS256 JWT & `(tid, oid)` mapping | `test_entra_jwt_validation_and_key_rotation` + `GET /api/v1/workspaces` (`200`) | PASSED |
| JWKS signing-key rotation (`kid` refresh) | `key-2` triggers single JWKS refresh (`fetch_calls["jwks"] == 2`) | PASSED |
| Invalid signature & unsupported `alg=none` | Tampered sig & `alg=none` rejected (`401`) | PASSED |
| Expired (`exp`) & not-yet-valid (`nbf`) tokens | Rejected (`401`) | PASSED |
| Wrong `iss`, wrong `aud`, Graph token, ID token | Rejected (`401`) | PASSED |
| Wrong `tid`, missing `scp`, unauthorized `azp` | Rejected (`403`) | PASSED |
| Enterprise mode disables demo auth & tokens | `POST /api/v1/demo/session` (`403`), demo Bearer (`401`) | PASSED |
| Cross-workspace & unmapped `(tid, oid)` denial | `demo-restricted` (`403`), unmapped `oid` (`403`) + audit rows | PASSED |
| Disabled principal / mapping denial | `is_disabled=True` -> `403` + `security_audit_events` | PASSED |
| Shared-channel missing/restricted audience | Unconfigured shared `channel` in enterprise mode -> `403` | PASSED |
| RLS connection-pool isolation | `SET LOCAL` cleared across pooled transactions (`SELECT` empty) | PASSED |
| Stale packet freshness after scope revocation | `recheck_packet_freshness_and_auth` returns `False` | PASSED |

## 3. Executed Commands & Results
- **Alembic migration:** `D:\sarathi-cache\envs\sarathi-rag\python.exe -m alembic upgrade head` -> `0` (`0003_entities_and_episodes -> 0004_enterprise_auth_and_audit`)
- **Backend lint & full suite:** `ruff check . && pytest -q` -> `All checks passed!`, `54 passed, 1 warning in 83.17s` (1 upstream Starlette `BlockingPortal` DeprecationWarning; zero Gemini calls)
- **Teams bot lint & suite:** `ruff check . && pytest -v` -> `All checks passed!`, `13 passed, 7 warnings in 4.33s` (upstream `microsoft_teams` warnings)
- **Frontend lint, typecheck, build, tests:**
  - `npm run lint` -> `0`
  - `npm run typecheck` -> `0`
  - `npm run build` -> `0` (`dist/assets/index-BfRKUEFt.js 229.68 kB`)
  - `npx vitest run tests --pool=forks --poolOptions.forks.singleFork` -> `0` (`3 passed`)

## 4. Remaining Limitations
- **Live Microsoft Entra verification:** Actual Microsoft-issued token validation and organizational PKCE sign-in remain pending Microsoft Entra Application Developer permission in the PearlThoughts tenant.
