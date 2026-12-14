# Module 14 Test Report — Sarathi RAG Backend Integration

**Status:** `APPROVED` (`GREEN SIGNAL MODULE 14`, 2026-12-10)  
**Branch:** `feature/sarathi-teams-production`  
**Date:** 2026-12-10  

---

## 1. Implementation Summary

Module 14 connects the isolated Microsoft Teams bot (`teams-bot/`, Python 3.12, `microsoft-teams-apps==2.2.0`, `127.0.0.1:3978`) to the existing FastAPI RAG backend (`backend/`, Python 3.11.18, `127.0.0.1:8000`) without duplicating embeddings, retrieval, reranking, entity linking, or LLM orchestration:

1. **Signed Service-to-Service Authentication (`backend/app/auth/teams_service.py`, `teams-bot/app/services/rag_client.py`):**
   - Requests to `POST /api/v1/teams/query` and `GET /api/v1/teams/queries/{query_id}` require `X-Sarathi-Service-Id`, `X-Sarathi-Timestamp`, `X-Sarathi-Nonce`, and `X-Sarathi-Signature`.
   - HMAC-SHA256 signature binds `service_id`, HTTP `method`, `path`, `query_string`, `timestamp`, `nonce`, SHA-256 of the request body, `tenant_id`, `user_id`, `conversation_type`, and `conversation_id`, verified via `hmac.compare_digest` with a ±60 s TTL and bounded `ReplayNonceCache` on both submission and polling.
2. **Fail-Closed Pilot Identity, Query-ID Isolation & Question Policy (`backend/app/auth/teams_service.py`, `backend/app/api/routes.py`):**
   - `resolve_teams_pilot_identity` maps only explicitly allowlisted `TEAMS_PILOT_USER_IDS` (and `TEAMS_PILOT_SHARED_CONVERSATIONS` for `team` / `groupChat` scopes) to `demo-payment`; caller-supplied `workspace_id` overrides, unknown users, and unapproved shared channels are rejected with `403 Forbidden`.
   - `teams_job_owners` binds every `query_id` to `(tenant_id, user_id, conversation_id)` so another pilot user or conversation receives `404 Not Found`.
   - `is_approved_synthetic_question` preserves the strict synthetic-question policy so real company conversations or arbitrary free text never reach Gemini.
   - `GET /api/v1/teams/queries/{query_id}` runs `recheck_packet_freshness_and_auth` on poll to surface `evidence_changed` if underlying records are edited mid-flight.
3. **Async Polling & Adaptive Card Formatting (`teams-bot/app/handlers/messages.py`, `teams-bot/app/formatters/teams_response.py`):**
   - Sends `TypingActivityInput()` promptly, polls asynchronously via `httpx.AsyncClient` (`rag_poll_interval_seconds=0.4`, `rag_total_timeout_seconds=45.0`), and replies with `MessageActivityInput().add_card(card)` (`microsoft_teams.cards.AdaptiveCard`).
   - Formats `Recorded Facts`, `Reported Statements`, `Inferred Risks`, `Proposed Actions`, `Limitations`, and `Sources & Citations` while redacting `127.0.0.1`/`localhost` URLs and omitting confidence percentages.

---

## 2. Live Microsoft 365 Agents Playground + Gemini 3.5 Flash-Lite Verification

With human approval for the 5-call live `gemini-3.5-flash-lite` batch (plus 1 exact SQL lookup bypass), all 6 queries were executed end-to-end through `Agents Playground (:56150)` → `teams-bot (:3978)` → `FastAPI (:8000)` → `PostgreSQL (:5432)`:

| # | Query Type | Question | Route / Provider | Bot End-to-End Latency (`latency_ms`) | Result |
|---|---|---|---|---|---|
| 1 | Exact Jira SQL Lookup | `What is the current status of PAY-104?` | Exact SQL Lookup (LLM bypassed, 0 Gemini calls) | `3612.62` | `201 Created` (`In Progress`, `Aarav Mehta`, `High`, `2026-11-27T22:30:00+05:30`, `[E1]`) |
| 2 | GitHub-grounded | `What does the payment gateway specification require before release?` | Hybrid + MiniLM + Gemini 3.5 Flash-Lite | `3529.82` | `201 Created` (Adaptive Card with citations) |
| 3 | Teams-grounded | `What blockers or delays were reported in Teams for PAY-104?` | Hybrid + MiniLM + Gemini 3.5 Flash-Lite | `3239.77` | `201 Created` (Adaptive Card with citations) |
| 4 | Jira-grounded | `What changed in PAY-104 assignee and status?` | Hybrid + MiniLM + Gemini 3.5 Flash-Lite | `2296.32` | `201 Created` (Adaptive Card with citations) |
| 5 | Cross-source (`PAY-104`) | `Why is PAY-104's Friday release at risk even though Jira says In Progress?` | Episode + Hybrid + Gemini 3.5 Flash-Lite | `2314.89` | `201 Created` (distinguishes Jira `[E1]` vs Teams blocker `[E4]`) |
| 6 | Abstention | `Does Sarathi have production approval to deploy PAY-104 today?` | Hybrid + MiniLM + Gemini 3.5 Flash-Lite | `2735.42` | `201 Created` (safe abstention) |

**Live Unauthorized Identity Check:** Before adding Playground's `Alex Wilber` (`00000000-0000-0000-0000-000000000020`) to `TEAMS_PILOT_USER_IDS` in `.env`, the live backend rejected the request with `403 Forbidden` and zero Gemini calls.

**Captured Screenshots:**
- `docs/test-reports/screenshots/09-teams-playground-exact.png` — Exact SQL Lookup Adaptive Card (`LLM bypassed`, `[E1] Jira: PAY-104`).
- `docs/test-reports/screenshots/10-teams-playground-cross-source.png` — Cross-source `PAY-104` Adaptive Card (`Recorded Facts` `[E1]` + `Reported Statements` `[E4]` + `Sources & Citations`).

**Measured Exact SQL Lookup Overhead Investigation (`3612.62 ms`):**
Query #1 was the first request after FastAPI startup. In `backend/app/api/routes.py` (`run_teams_query`), `_get_runtime_providers(request, settings)` synchronously initializes the ONNX BGE-Small embedding provider, ONNX MiniLM reranker, and tokenizers on first request before dispatching `execute_rag_query`. Per `task-1511.log`: `typing 202` completed at `10:20:47,433`, `POST /api/v1/teams/query` returned at `10:20:50,256` (`+2823 ms` cold provider initialization), the first `GET /api/v1/teams/queries/{id}` poll completed at `10:20:50,685` (`+429 ms`), and `201 Created` reply logged `3612.62 ms` total (with `0` Gemini calls).

**Manual Claim Verification (Observed in Screenshots):**
- `09-teams-playground-exact.png`: `"Jira records PAY-104 (Integrate Merchant Payment Gateway v2) with status 'In Progress', assignee 'Aarav Mehta', priority 'High', and due date 2026-11-27T22:30:00+05:30. [E1]"` matches `[E1] Jira: PAY-104: Integrate Merchant Payment Gateway v2 (PAY-104)`.
- `10-teams-playground-cross-source.png`: Recorded Facts (`PAY-104 is currently marked as In Progress in Jira. [E1]`; `An acceptance criterion for PAY-104 is that integration tests must pass in the partner sandbox and QA sign-off must be recorded by Priya Nair. [E1]`) and Reported Statements (`Priya Nair reported that the team is blocked on integration tests for PAY-104 because merchant sandbox credentials have not arrived yet. [E4]`) match `[E1] Jira: PAY-104` and `[E4] Teams: Teams #payment-release-standup (conv-pay-release)`.

**Upstream SDK Warnings:**
- `teams-bot`: `1 ExperimentalWarning: HtmlWidgetSecurityPolicy` (`microsoft_teams/apps/utils/html_widget.py:25`) and `4 DeprecationWarning: The bot client is deprecated` (`microsoft_teams/api/clients/api_client.py:74`).
- `backend`: `1 DeprecationWarning: The anyio.abc.BlockingPortal alias is deprecated` (`starlette/testclient.py:40`).

---

## 3. Resource & Memory Measurements (4-Process Live Stack)

Measured while `PostgreSQL`, `FastAPI`, `teams-bot`, and `Agents Playground` were running simultaneously:
- **System RAM:** `592.8 MB` free / `7876.7 MB` total
- **Teams Bot (`127.0.0.1:3978`, Python 3.12):** `WS = 24.1 MB`, `PeakWS = 98.2 MB`
- **RAG Backend (`127.0.0.1:8000`, Python 3.11.18):** `WS = 73.8 MB`, `PeakWS = 505.1 MB`
- **PostgreSQL 16.15 (`127.0.0.1:5432`, 8 processes):** `WS = 64.2 MB`, `PeakWS = 138.9 MB`
- **Agents Playground (`127.0.0.1:56150`, Node):** `WS = 39.2 MB`, `PeakWS = 109.2 MB`

---

## 4. Mandatory Acceptance Criteria Mapping

| Requirement | Executed Verification | Outcome |
|---|---|---|
| Signed service-to-service HMAC auth, replay & tamper rejection | `backend/tests/test_teams_service_api.py::test_teams_service_auth_pilot_acl_exact_lookup_policy_and_revision_refresh` | Passed (`401` on missing/invalid/expired/replayed/tampered signature) |
| Fail-closed pilot identity, workspace escalation & shared channel rejection | `backend/tests/test_teams_service_api.py::test_teams_service_auth_pilot_acl_exact_lookup_policy_and_revision_refresh` | Passed (`403` on unknown user, `workspace_id` override, unapproved channel) |
| Exact Jira SQL bypass (0 LLM calls) & synthetic question policy | `backend/tests/test_teams_service_api.py` + Playground Query #1 | Passed (`0` Gemini calls for `PAY-104` status & blocked free text) |
| Poll-time evidence revision & authorization recheck | `backend/tests/test_teams_service_api.py` (mid-poll revision bump) | Passed (`evidence_changed`) |
| Adaptive Card formatting & `localhost`/`127.0.0.1` URL redaction | `teams-bot/tests/test_rag_integration.py::test_adaptive_card_formatting_and_localhost_url_redaction` | Passed (no confidence %, localhost URLs stripped) |
| Async polling, timeout, quota (429), malformed JSON & backend unavailable | `teams-bot/tests/test_rag_integration.py::test_rag_client_polling_timeout_quota_malformed_and_unavailable` | Passed |
| Handler deduplication + quota error reply | `teams-bot/tests/test_rag_integration.py::test_handler_with_rag_client_deduplication_and_quota_reply` | Passed |
| Live Playground E2E Adaptive Card delivery | 6 Playground queries (`09-teams-playground-exact.png`, `10-teams-playground-cross-source.png`) | Passed (`201 Created` on all 6) |

---

## 5. Regression Test Results

| Suite | Command | Result |
|---|---|---|
| `teams-bot` lint | `ruff check .` | `All checks passed!` (exit 0) |
| `teams-bot` tests | `pytest -v` | `9 passed, 5 warnings in 5.99s` (exit 0; 5 upstream SDK warnings documented in Module 13) |
| `backend` lint | `ruff check .` | `All checks passed!` (exit 0) |
| `backend` tests | `pytest -q` | `42 passed, 1 warning in 61.14s` (exit 0; Starlette `BlockingPortal` DeprecationWarning) |
| `frontend` lint & typecheck | `npm run lint && npm run typecheck` | Passed (exit 0) |
| `frontend` unit tests & build | `npx vitest run tests --pool=forks && npm run build` | `3 passed` (`4.57s`), `vite build` `✓ built in 14.49s` (exit 0) |

---

## 6. Remaining Limitations (Deferred to Modules 15–18)

- Live Microsoft Entra ID / Bot Framework JWT verification, HTTPS dev tunnel, Teams app manifest packaging, and tenant upload remain deferred to Modules 15–16.
- Production Entra-to-principal mapping, channel/group audience intersection, and PostgreSQL-backed activity deduplication remain deferred to Module 17.
- Enterprise private-data LLM support (Ollama / Azure OpenAI) remains deferred to Module 18; `teams-bot` currently operates strictly in `synthetic_demo_pilot` mode.

*(Note: Final acceptance verification added query-parameter HMAC binding, poll replay assertion, and per-identity/conversation `query_id` isolation tests; `backend/tests/test_teams_service_api.py` passed `1 passed, 1 warning in 10.67s`, and `teams-bot` passed `9 passed, 5 warnings in 6.18s`.)*
