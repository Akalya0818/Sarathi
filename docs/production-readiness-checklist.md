# Sarathi Production Readiness Checklist

## A. Locally Implemented and Verified
- [x] PostgreSQL 16.15 + pgvector 0.8.6 schema, Alembic migrations (`0001`–`0005`), `ENABLE` & `FORCE ROW LEVEL SECURITY`
- [x] Source-aware chunking, BGE-Small ONNX (384d), FTS, RRF, MiniLM reranking, dependency-aware retrieval, delivery episodes
- [x] Durable PostgreSQL job queue, `DurableWorkerService`, checkpoint-safe sync, persistent HMAC nonces & Teams activity dedup
- [x] Entra RS256 JWKS validator + PKCE SPA flow (tested with ephemeral RSA-2048 keys)
- [x] React dashboard + Teams bot (`79/79` automated tests passing across backend, bot, and frontend)

## B. Live Synthetic Integration Verified
- [x] Live synthetic Jira Cloud (`PAY-1`..`PAY-9`) ingestion, reversible status transition, alias resolution, and citations (Module 18A)
- [x] Live synthetic private GitHub (`Nithesraa/sarathi-payment-demo`) ingestion, commit-pinned citations, and reversible update (Module 18B)
- [x] Synthetic Teams bot end-to-end Playground & Gemini free-tier citation generation (Modules 14, 18A, 18B)

## C. Implemented but External Verification Pending
- [ ] Live Microsoft Entra ID token issuance and organizational PKCE sign-in
- [ ] Live Microsoft Graph `ChannelMessage.Read.Group` channel ingestion
- [ ] Live Teams App (`teams-app/sarathi-teams-app.zip`) sideloading and `@Sarathi` channel mention test

## D. Company Infrastructure or Policy Required
- [ ] PearlThoughts Entra Application Developer permission / admin app registration
- [ ] Approved HTTPS hosting / ingress for Teams bot `:3978` and frontend
- [ ] Approved enterprise LLM provider (or internal Ollama host) for non-synthetic company data
- [ ] Company `postgres_admin` full backup & restore verification in staging
