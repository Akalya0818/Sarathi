# Sarathi — Production Extension & Microsoft Teams Implementation Plan (Modules 12–20)

**Baseline:** Modules 00–11 (Profile C Ultra Lite RAG demo) retained intact.  
**Target Branch:** `feature/sarathi-teams-production`  
**Execution Rule:** Implement strictly one module at a time; pass all mandatory tests; obtain explicit `GREEN SIGNAL MODULE XX` before starting the next module.

## Revised Execution Order & Dependency Graph (2026-12-16)

```text
Module 12 (APPROVED) -> Module 13 (APPROVED) -> Module 14 (APPROVED)
  ├── [BLOCKED: Entra 403] Module 15 (Teams Registration) -> Module 16 (Live Teams Test)
  └── [APPROVED INDEPENDENTLY]
        Module 18A (Live Jira Cloud Synthetic Pilot)
          -> Module 18B (Live GitHub Integration)
          -> Module 18C (Microsoft Teams Graph Connector — fixtures/mocks)
          -> Module 17 (Enterprise Identity & Authorization — offline JWT/ACL)
          -> Module 19A (Automated Sync & Reliability)
          -> Module 19B (RAG Performance & Retrieval Optimization)
          -> Module 19C (Production Security & Evaluation)
          -> Module 20 (Production Deployment Preparation)
```

---

## Module 12 — Production and Teams Preflight
- **Objective:** Audit existing project/hardware/Git, verify official Microsoft Teams SDK (`microsoft-teams-apps 2.2.0`), design isolated `teams-bot/` architecture, document production gaps, and record tenant permissions.
- **Tasks:** Project/Git audit, environment inspection, Microsoft Learn SDK research, architecture/gap/checklist/roadmap docs, Module 12 report.
- **Dependencies:** Modules 00–11 complete.
- **Security Requirements:** Zero dependency installs, zero tunnels, zero app registrations, zero company data access.
- **Mandatory Tests:** Read-only OS/RAM/disk/Python/Node/Git/port/cache verification + doc accuracy check.
- **Acceptance Criteria:** All 5 Module 12 deliverables complete; custom app upload recorded as manually verified.
- **Approval Gate:** `GREEN SIGNAL MODULE 12`.

## Module 13 — Teams Bot Foundation (`teams-bot/`)
- **Objective:** Create `feature/sarathi-teams-production` branch and build the isolated `teams-bot/` service on port `3978` in a dedicated Python `3.12+` environment (`D:\sarathi-cache\envs\sarathi-teams`), testable locally with Microsoft 365 Agents Playground.
- **Tasks:** Create Python 3.12 Conda env on `D:`, install `microsoft-teams-apps` (`2.2.0`) & `httpx`, implement `@app.on_message` handler, `strip_mentions_text()`, activity deduplication, scope detection (`personal`, `team`, `groupChat`), and health endpoint.
- **Dependencies:** `GREEN SIGNAL MODULE 12`; approval for Python 3.12 env + Teams SDK install.
- **Security Requirements:** Local unauthenticated Playground flag gated strictly behind `TEAMS_LOCAL_PLAYGROUND=true` (fail-closed in production); zero DB/LLM secrets in `teams-bot`.
- **Mandatory Tests:** Unit tests for `@mention` stripping, dedup, scope parsing, and Agents Playground end-to-end echo/routing test; existing backend/frontend regression.
- **Acceptance Criteria:** `teams-bot` boots on `127.0.0.1:3978`, handles `@Sarathi` mentions in Playground, and passes unit/lint tests.
- **Approval Gate:** `GREEN SIGNAL MODULE 13`.

## Module 14 — Existing RAG Backend Integration
- **Objective:** Connect `teams-bot` (`:3978`) to existing FastAPI RAG backend (`:8000`) via a dedicated, authenticated service-to-service endpoint (`POST /api/v1/teams/query`) without duplicating retrieval/LLM logic.
- **Tasks:** Implement signed service-to-service auth, narrow synthetic-pilot user mapping, async job polling, timeout/error handling, and Teams citation formatter (facts vs inference + `E1..En` references + limitations).
- **Dependencies:** `GREEN SIGNAL MODULE 13`.
- **Security Requirements:** Reject untrusted caller headers; retain synthetic-only Gemini provenance guard; never expose `/api/v1/demo/session` or admin endpoints.
- **Mandatory Tests:** Mocked Teams activity -> real RAG backend -> synthetic `PAY-104` cited reply, exact Jira SQL lookup, abstention, timeout, quota exhaustion, and duplicate-activity idempotency tests.
- **Acceptance Criteria:** Complete Teams-bot-to-RAG pipeline verified locally with synthetic data and zero regressions.
- **Approval Gate:** `GREEN SIGNAL MODULE 14`.

## Module 15 — Teams App Registration and Packaging (`teams-app/`)
- **Objective:** Create Teams App Manifest `v1.19` (`teams-app/manifest.json`), icons, and zip package for `personal`, `team`, and `groupChat` scopes, and complete developer-assisted Entra/Bot registration.
- **Tasks:** Author `manifest.json` (`validDomains` scoped to approved tunnel), validate package schema, guide manual Bot/Entra registration in Teams Developer Portal, configure `BOT_ID` / `BOT_SECRET` in local `.env` (never committed).
- **Dependencies:** `GREEN SIGNAL MODULE 14`; verified Developer Portal & bot registration permissions.
- **Security Requirements:** `dangerously_allow_unauthenticated_requests=False` enforced; real Bot Framework JWT validation active; zero secrets in `manifest.json` or Git.
- **Mandatory Tests:** Manifest schema validation, zip packaging check, JWT rejection test for unauthenticated requests to `:3978`.
- **Acceptance Criteria:** Valid Teams app package ready for custom upload; JWT enforcement verified.
- **Approval Gate:** `GREEN SIGNAL MODULE 15`.

## Module 16 — Live Teams Chatbot Testing Using Synthetic Data
- **Objective:** Sideload Sarathi into the approved PearlThoughts pilot Teams channel via an approved HTTPS tunnel (`:3978` only) and verify `@Sarathi` Q&A using synthetic fixtures only.
- **Tasks:** Start approved tunnel to `127.0.0.1:3978`, upload custom app to test channel, test `@Sarathi` in `team`, `groupChat`, and `personal` scopes with synthetic `PAY-104` / `RAG-101` questions, verify thread reply formatting and close tunnel afterward.
- **Dependencies:** `GREEN SIGNAL MODULE 15`; approved tunnel & pilot test channel.
- **Security Requirements:** Synthetic workspace (`demo-payment`) only; confidential/real-company questions blocked before Gemini; tunnel closed when testing ends.
- **Mandatory Tests:** Live Teams `@mention` smoke tests (channel, group chat, 1:1), non-synthetic/confidential query rejection test, zero unauthorized evidence leakage.
- **Acceptance Criteria:** Employee mentions `@Sarathi` in Teams and receives accurate, cited, synthetic-only reply in-thread.
- **Approval Gate:** `GREEN SIGNAL MODULE 16`.

## Module 17 — Enterprise Identity and Authorization
- **Objective:** Replace pilot identity mapping with Microsoft Entra ID (`tenant_id` + `aad_object_id` + group claims) and **audience-level authorization** for shared Teams channels and group chats.
- **Tasks:** Add `entra_mappings` / audience policy tables via Alembic migration, enforce intersection of requester + channel audience permissions, fail-closed or redirect to 1:1 chat when audience is narrower than requester, disable demo login in production mode.
- **Dependencies:** `GREEN SIGNAL MODULE 16`.
- **Security Requirements:** Forced PostgreSQL RLS preserved; shared channel never receives evidence accessible only to the requester; forged/cross-tenant tokens rejected (`401`/`403`).
- **Mandatory Tests:** Cross-tenant isolation, shared-channel audience-narrowing refusal, private 1:1 fallback, Entra claim validation, and full RLS regression.
- **Acceptance Criteria:** 100% pass on audience-level isolation and enterprise identity tests.
- **Approval Gate:** `GREEN SIGNAL MODULE 17`.

## Module 18A — Live Jira Cloud Synthetic Pilot Integration (Independent)
- **Objective:** Connect Sarathi to the manually verified Free Jira Cloud workspace (`https://nithesraa006-1796886487744.atlassian.net`, `JIRA_PROJECT_KEY=PAY`, `JIRA_BOARD_ID=3`, Space: `Sarathi Payment Engineering`, Kanban, Free) in `live_synthetic` mode while Module 15 remains blocked on Entra 403, preserving all existing fixture connectors and RAG strategies.
- **Tasks:** Research Jira Cloud REST v3 (`/rest/api/3/search/jql`, scoped API gateway `api.atlassian.com/ex/jira/{cloudId}`), configure separate short-lived seeding & read-only tokens in `backend/.env`, implement idempotent synthetic seeding with durable fixture-to-live issue key mapping, implement `live_synthetic` connector with comment/changelog pagination, incremental sync watermarks, `429 Retry-After` handling, and strict synthetic content-hash provenance verification.
- **Dependencies:** `GREEN SIGNAL MODULE 14` (independent of Module 15–17 Entra registration).
- **Security Requirements:** Scoped backend-only tokens, `PAY` project restriction, strict synthetic content-hash verification (any unverified/manual non-synthetic Jira edit quarantined from Gemini free tier with zero external LLM calls), no public webhooks or tunnels.
- **Mandatory Tests:** Auth/401/403/404, unauthorized project rejection, JQL scope enforcement, pagination, idempotent seeding, fixture-to-live key mapping, ADF parsing, comments/changelogs, rate limits, incremental sync, deletion/permission reconciliation, exact Jira lookup, cross-source retrieval, RLS isolation, provenance quarantine, and full Teams bot/backend/frontend regression.
- **Approval Gate:** `GREEN SIGNAL MODULE 18A`.

## Module 18B — Approved Production Data and Enterprise LLM Provider
- **Objective:** Integrate an enterprise-approved private LLM provider (e.g., Azure OpenAI or self-hosted Ollama on >= 16 GB RAM host) and scoped read-only production connectors (GitHub, Jira, approved Teams channels).
- **Tasks:** Implement enterprise `LLMProvider` adapter, unlock provenance guard ONLY for approved enterprise LLM (never Gemini free tier), implement incremental sync + webhook/delta handling + Graph least-privilege ingestion, and implement Jira Cloud API authentication, automated synthetic issue population (if authorized), and live Jira connector against the manually verified Free Jira Cloud workspace (`https://nithesraa006-1796886487744.atlassian.net`, `JIRA_PROJECT_KEY=PAY`, `JIRA_BOARD_ID=3`, Space: `Sarathi Payment Engineering`, Kanban, Free subscription, currently 1 user / 0 work items). Existing fixture connectors and all approved RAG strategies remain preserved until Module 18.
- **Dependencies:** `GREEN SIGNAL MODULE 17`; approved enterprise LLM & scoped connector credentials.
- **Security Requirements:** Gemini free tier permanently blocked from production/confidential data; secrets in managed vault; least-privilege Graph scopes only.
- **Mandatory Tests:** Provenance guard blocks Gemini on production records (`0` calls), enterprise LLM grounded generation + citation validation, incremental sync & deletion/revocation propagation.
- **Acceptance Criteria:** Grounded answers on approved company pilot data with zero Gemini free-tier leakage.
- **Approval Gate:** `GREEN SIGNAL MODULE 18`.

## Module 19 — Production Hardening and Evaluation
- **Objective:** Harden durability, concurrency, rate limiting, observability, backups, and run full production evaluation + security/load testing.
- **Tasks:** Persist async query jobs & dedup state in PostgreSQL, add per-user/channel rate limiting, structured redacted logging, backup/retention scripts, CI/CD workflow, and production evaluation + load tests.
- **Dependencies:** `GREEN SIGNAL MODULE 18`.
- **Security Requirements:** Redacted logs, load/abuse protection, restart durability without dropping or leaking jobs.
- **Mandatory Tests:** Load test, restart recovery test, full security & citation integrity suite, full backend + frontend + bot regression.
- **Acceptance Criteria:** Production SLOs, evaluation thresholds, and zero-leakage security gates met.
- **Approval Gate:** `GREEN SIGNAL MODULE 19`.

## Module 20 — Production Deployment and Controlled Rollout
- **Objective:** Deploy Sarathi to company-approved hosting, submit app to org catalog (`Submit an app to your org`), execute controlled pilot rollout, and sign off production acceptance.
- **Tasks:** Deploy PostgreSQL + FastAPI + `teams-bot` to company host behind TLS, submit manifest to PearlThoughts org app catalog, run pilot monitoring & final acceptance sign-off.
- **Dependencies:** `GREEN SIGNAL MODULE 19`.
- **Security Requirements:** Zero dev tunnels, demo routes disabled, managed secrets active, audit logging enabled.
- **Mandatory Tests:** Production smoke test, health/readiness verification, org-catalog Teams `@Sarathi` verification, rollback drill.
- **Acceptance Criteria:** Production deployment live, monitored, and signed off by engineering leadership.
- **Approval Gate:** `GREEN SIGNAL MODULE 20`.
