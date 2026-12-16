# Sarathi Production Security Assessment (Module 19C)

**Date:** 2026-12-16
**Scope:** Local end-to-end security review of Backend (`FastAPI`, PostgreSQL 16 + pgvector), Teams Bot (`microsoft-teams-apps==2.2.0`), and Frontend (`React + TypeScript`).

## 1. Security Controls Verified
- **Authentication & Fail-Closed Mode:** `AUTH_MODE=enterprise` disables `POST /api/v1/demo/session` (`403`), rejects demo tokens (`401`), enforces RS256 JWKS validation + key rotation, rejects Graph/ID tokens, enforces `tid`/`aud`/`iss`/`scp`/`roles`/`azp` allowlists, and blocks disabled employees (`403`) with structured `security_audit_events` logging.
- **Row-Level Security & Least Privilege:** Runtime backend uses `sarathi_app` (non-superuser, non-owner, no `BYPASSRLS`). `SET LOCAL` (`app.workspace_id`, `app.scope_keys`) isolates pooled connections. All workspace-scoped tables enforce `ENABLE` and `FORCE ROW LEVEL SECURITY`.
- **Service-to-Service & Teams Bot Security:** HMAC-SHA256 signatures bind method, path, query, timestamp, nonce, body hash, and Teams identity context; persistent PostgreSQL `service_nonces` and `teams_activity_dedup` survive restarts.
- **AI Security & Synthetic Provenance Guard:** Untrusted document injections and unapproved/confidential user questions are blocked by `validate_synthetic_provenance_for_gemini` before any Gemini API call (`0` unauthorized calls). Fabricated citations (`[E99]`) are rejected by `validate_and_build_citations`.
- **Application Hardening (Added in 19C):** Added `X-Correlation-ID` propagation and a `1 MB` request payload limit (`HTTP 413`) in [main.py](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/app/main.py), plus authenticated non-secret `/api/v1/ops/summary` in [routes.py](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/app/api/routes.py).

## 2. Findings & Remediation
| Severity | Finding | Resolution |
|---|---|---|
| Medium | Missing explicit HTTP request size cap & correlation ID header | Added 1 MB `Content-Length` limit (`413`) and `X-Correlation-ID` middleware in `main.py` (Fixed). |
| Low | In-memory embedding/rerank caches lacked explicit `clear_cache()` control | Added `clear_cache()` methods on `BgeSmallOnnxProvider` & `MiniLmOnnxReranker` (Fixed). |
| Info (External) | Live Microsoft Entra App registration & Graph consent pending tenant admin | Kept `AUTH_MODE=demo` / `SYNC_TEAMS_ENABLED=false` until company authorization is granted. |

> Note: Passing finite automated tests demonstrates strong local enforcement of tested controls, not the mathematical absence of all possible vulnerabilities.
