# Sarathi — Microsoft Teams Integration Architecture (Proposed)

**Status:** Module 12 Preflight Proposal (`PASSED — AWAITING HUMAN APPROVAL`)  
**Target Branch:** `feature/sarathi-teams-production` (proposed; not yet created)

---

## 1. Verified SDK & Tooling Findings

Based on official Microsoft Learn documentation (`learn.microsoft.com/en-us/microsoftteams/platform/teams-sdk/`):

- **Recommended Python SDK:** `microsoft-teams-apps` (`2.2.0`) + `microsoft-teams-api` (`2.2.0`/`2.2.1`) (replaces legacy BotBuilder v4; `microsoft-teams-botbuilder` is compatibility-only).
- **Python Version:** Python `3.12+` required by the Teams SDK. Our existing RAG backend runs in `D:\sarathi-cache\envs\sarathi-rag` (`Python 3.11.18`), so `teams-bot/` will use an isolated Python `3.12` (or system `3.13.5`) environment without altering `sarathi-rag`.
- **Developer Tooling:** `@microsoft/teams.cli` (`teams`) and `@microsoft/m365agentsplayground` (`agentsplayground`). Official quickstart lists Node.js `24+` (local machine currently has `v22.16.0` — compatibility or Node upgrade will be verified before installing in Module 13).
- **Manifest & Scopes:** Teams App Manifest `v1.19` with `bots[].scopes = ["personal", "team", "groupChat"]`.
- **`@mention` Extraction:** `ctx.activity.strip_mentions_text().text` on `MessageActivity` via `@app.on_message`.

---

## 2. Isolated Repository & Service Topology

```text
sarathi-rag-demo/
  backend/        # Existing FastAPI RAG service (127.0.0.1:8000, Python 3.11.18)
  frontend/       # Existing React + Vite UI (127.0.0.1:5173, Node v22.16.0)
  teams-bot/      # NEW isolated Teams bot service (127.0.0.1:3978, Python 3.12+)
  teams-app/      # NEW Teams manifest.json, icons, and zip packaging
  scripts/        # Startup, warmup, and shutdown scripts
  docs/           # Architecture, gap analysis, checklists, test reports
  evaluation/     # Frozen evaluation datasets & results
```

### End-to-End Component Architecture

```mermaid
flowchart LR
    M365["Microsoft Teams\n(Personal / Team Channel / Group Chat)"] -->|HTTPS Tunnel\nBot Framework JWT| BOT["teams-bot Service\n127.0.0.1:3978\n(microsoft-teams-apps 2.2.0)"]
    BOT -->|127.0.0.1 Service-to-Service\nSigned Service Token + Verified Entra IDs| API["Existing FastAPI RAG Backend\n127.0.0.1:8000"]
    API --> PG[("PostgreSQL 16.15 + pgvector 0.8.6\nForced RLS (sarathi_app)")]
    API --> ONNX["ONNX BGE-Small (384d) + MiniLM"]
    API --> GUARD["Provenance Guard"]
    GUARD -->|Synthetic Pilot Only| GEM["Gemini 3.5 Flash-Lite"]
    GUARD -.->|Production Private Data (Module 18)| ENT["Approved Enterprise LLM"]
```

- **Zero Duplication:** `teams-bot/` owns ONLY Teams protocol handling, JWT validation, `@mention` stripping, deduplication, and Adaptive Card / Markdown reply formatting. It never loads ONNX models, accesses PostgreSQL directly, or calls LLMs directly.
- **Network Isolation:** Only `teams-bot` (`:3978`) is reachable via an approved HTTPS tunnel during Teams testing. PostgreSQL (`:5432`), FastAPI (`:8000`), Vite (`:5173`), `/api/v1/demo/session`, and admin APIs remain bound strictly to `127.0.0.1`.

---

## 3. Message & Query Sequence Flow

```mermaid
sequenceDiagram
    autonumber
    participant U as Employee in Teams
    participant T as Microsoft Teams Service
    participant B as teams-bot (:3978)
    participant R as FastAPI RAG (:8000)
    participant DB as PostgreSQL + RLS

    U->>T: "@Sarathi Why is PAY-104 at risk?"
    T->>B: POST /api/messages (Bot Framework JWT)
    B->>B: Validate JWT, check activity.id dedup, strip @mention
    B->>B: Extract tenantId, aadObjectId, conversationId, scope (personal/team/groupChat)
    B->>R: POST /api/v1/teams/query (service auth + verified identity + audience context)
    R->>DB: Resolve principal + workspace ACL + audience intersection (SET LOCAL RLS)
    alt Unauthorized or Audience Mismatch
        R-->>B: 403 / fail-closed (or suggest private 1:1 chat)
        B-->>T: Safe refusal reply (no evidence leaked)
    else Authorized
        R->>R: Hybrid retrieval + RRF + MiniLM rerank + Provenance Guard + LLM + Citation Check
        R-->>B: Grounded answer + verified citations (E1..En)
        B->>B: Format Teams reply (facts vs inference + citations + limitations)
        B-->>T: Reply in original Teams thread / chat
    end
```

---

## 4. Conversation Scopes, Reliability & Security Controls

| Concern | Proposed Design |
|---|---|
| **Scopes** | `personal` (1:1), `team` (channel thread reply via `replyToId`), `groupChat` (`@mention` required). |
| **Duplicate Protection** | Bounded in-memory (pilot) / PostgreSQL-backed (prod) idempotency cache keyed on `(tenant_id, activity.id)` to ignore Bot Framework retries. |
| **Async & Timeouts** | `teams-bot` acknowledges Teams webhook promptly (`200`/`202`), polls `/api/v1/queries/{id}` with bounded timeout, and sends a fallback status message if the backend or LLM times out. |
| **Identity & Audience Auth** | Never trust caller-supplied headers. `teams-bot` validates the Microsoft JWT and forwards verified `(tenant_id, aad_object_id, conversation_type, channel_id)`. In shared `team`/`groupChat` scopes, the RAG backend intersects permissions across the channel/audience (or fails closed and instructs the user to ask in 1:1 `personal` chat). |
| **Pilot Data Boundary** | Initial pilot maps only explicitly allowlisted PearlThoughts test user(s) to the synthetic `demo-payment` workspace. Real Teams messages, confidential queries, and internal docs are blocked from Gemini free tier (`ProvenanceGuardError`). |
