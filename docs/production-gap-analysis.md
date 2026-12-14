# Sarathi — Production Architecture Gap Analysis

**Purpose:** Compare the current validated demo (Modules 00–11) against enterprise production requirements for PearlThoughts, separating **Mandatory Production Blockers** from **Optional Enhancements**.

---

## 1. Mandatory Production Blockers (Must Resolve Before Live Company Rollout)

| Area | Current Demo State (Modules 00–11) | Production Requirement |
|---|---|---|
| **1. Enterprise Authentication** | HMAC-signed demo tokens via `POST /api/v1/demo/session` (`demo-analyst`, `demo-restricted`). | Disable demo login in production; integrate Microsoft Entra ID (OIDC/JWT) and Bot Framework token validation. |
| **2. Tenant & Audience Authorization** | Single-principal workspace ACLs (`payment-reader`, `security-reader`). | Map Entra `tenant_id` + `aad_object_id` + security groups; enforce **audience-level authorization** in shared Teams channels/groupChats (fail closed or redirect to 1:1 chat if audience scope is narrower than requester). |
| **3. Service-to-Service Auth** | Direct frontend-to-backend bearer token; no `teams-bot` service yet. | Mutual service authentication (short-lived signed JWT or HMAC + mTLS/private network) between `teams-bot` (`:3978`) and FastAPI (`:8000`), bound to `127.0.0.1` / private VPC. |
| **4. Durable Query & Ingestion Jobs** | `QueryJobManager` stores async query jobs in process memory (`dict` + `threading.Lock`). | Persist query jobs, Teams activity deduplication keys, and retry state in PostgreSQL (or durable queue) so restarts do not drop in-flight jobs. |
| **5. Approved Enterprise LLM** | `gemini-3.5-flash-lite` free tier (15 RPM, **synthetic-only** provenance guard). | Provision an enterprise-approved private LLM (e.g., Azure OpenAI with tenant data boundary, or self-hosted Ollama/vLLM on >= 16–32 GB RAM server) before processing any real company data. |
| **6. Secrets Management** | Local `.env` file on disk. | Store Bot App Secret, Entra credentials, DB passwords, and LLM keys in Azure Key Vault / managed secrets store with rotation. |
| **7. Live Data Connectors** | `live_unverified` stubs; synthetic fixtures only. | Implement and verify read-only, least-privilege connectors (GitHub App/PAT, Jira Cloud OAuth/API, Microsoft Graph scoped to approved channels only) with incremental sync & webhook/delta tokens. |
| **8. Rate Limiting & Concurrency** | Single-worker local inference; no per-user/channel throttling. | Add per-user, per-channel, and per-tenant rate limiting in `teams-bot` and FastAPI to prevent quota exhaustion and noisy-neighbor stalls. |
| **9. Logging, Monitoring & Redaction** | Console/stdout logs; no centralized metrics or alerting. | Structured JSON logging with strict secret/PII redaction, correlation IDs (`activity_id` -> `query_id`), Prometheus/OpenTelemetry metrics, and health alerts. |
| **10. Backups & Data Retention** | Local `D:\sarathi-cache\pgdata` with no automated backup/retention. | Automated encrypted PostgreSQL backups, point-in-time recovery, and configurable retention/purge policies for chat logs, revisions, and tombstones. |
| **11. Company Hosting & TLS** | Local Windows 11 laptop (`8 GB RAM`, `127.0.0.1`). | Deploy on dedicated company VM/container host (>= 16 GB RAM) behind HTTPS reverse proxy/Azure App Service with no dev tunnels in production. |

---

## 2. Optional / Progressive Enhancements (Can Ship Incrementally)

| Area | Current State | Enhancement Path |
|---|---|---|
| **12. Retrieval Scalability (HNSW)** | Exact pgvector cosine (`22.73 ms` p50 on 39 chunks). | Add HNSW index once corpus exceeds ~10k–50k chunks, gated by filtered-recall benchmarking against exact search. |
| **13. Multi-Turn Conversational Memory** | Single-turn Q&A by default. | Bounded 3-turn thread memory keyed by Teams `conversation.id + replyToId`, re-authorized on every turn. |
| **14. Adaptive Cards & Feedback** | Plain/Markdown text citations. | Rich Teams Adaptive Cards with collapsible citations and thumbs-up/down feedback logging. |
| **15. CI/CD Pipeline** | Manual local `pytest`, `ruff`, `vitest`, `playwright`. | Automated GitHub Actions / Azure DevOps pipeline running lint, unit/integration tests, container builds, and security scans. |
| **16. Load & Chaos Testing** | Single-user latency & security benchmarks. | Concurrent multi-user load testing (Locust/k6) and failover drills prior to org-wide rollout. |
