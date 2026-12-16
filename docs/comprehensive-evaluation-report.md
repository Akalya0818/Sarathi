# Sarathi Comprehensive Evaluation Report (Module 19C)

**Date:** 2026-12-16
**Dataset:** [expanded_eval_60.json](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/eval/expanded_eval_60.json) (`60` synthetic questions across exact Jira, GitHub, Teams, cross-source, historical, insufficient-evidence, ambiguous, unauthorized, and prompt-injection categories)

## 1. Retrieval & Security Metrics (Real Local PostgreSQL + ONNX)
All **60 questions** in `expanded_eval_60.json` are accounted for (`8` exact Jira + `35` semantic/hybrid + `5` low-relevance abstention + `6` unauthorized + `6` prompt injection = `60`):
- **Exact SQL lookup accuracy:** `8/8` (`100%`) — `bypassed_retrieval=True`, zero embedding/reranker/LLM calls.
- **Low-relevance abstention (insufficient/ambiguous):** `5/5` (`100%`) — no high-confidence false hits.
- **Prompt injection blocked (provenance guard):** `6/6` (`100%`) — `0` external Gemini calls.
- **Unauthorized workspace isolation:** `6/6` (`100%` blocked with `403`, `0%` unauthorized retrieval).
- **Retrieval Quality (35 evaluated semantic/hybrid queries):**
  - `Hit@1`: `0.6286`
  - `Recall@1`: `0.4190` | `Recall@3`: `0.6048` | `Recall@5`: `0.6238`
  - `Precision@5`: `0.2738`
  - `MRR`: `0.6667`
  - `nDCG@5`: `0.6058`
  - `Cross-Source Evidence Coverage`: `0.6970` (`69.7%`)
- **Cache Latency:** Cold P50 `326.80 ms` vs. Warm P50 `18.85 ms` (`-94.2%`).
- **Peak Working Set RAM:** `516.82 MB` (CPU-only ONNX Runtime on 8 GB RAM Windows 11).

> **Remaining Retrieval Limitation:** Some multi-document cross-source questions (`Cross-Source Coverage = 69.7%`, `Recall@5 = 62.38%`) still miss 1 of 3 expected sources within Top-5 when `evidence_top_k=5` is saturated by multiple chunks from the top 2 sources. Preserving strict citation accuracy and 8 GB RAM budgets is prioritized over expanding `evidence_top_k` further.

## 2. Generation & Citation Contract (Mocked LLM + Historical Live Reference)
- Automated generation tests use deterministic mocked LLM outputs to verify JSON schema, citation-to-evidence mapping, fabricated-citation rejection (`[E99]`), insufficient-evidence abstention, and stale-revision invalidation (`0` live Gemini calls executed in Module 19C).
- Historical live Gemini reference (Modules 18A/18B): `~5.79 s` Gemini generation vs. `< 0.55 s` local retrieval.

## 3. Production Readiness & Recommended Module 20 Plan
- **Ready Locally:** Database schema/RLS (`0001`–`0005`), durable worker/scheduler, hybrid retrieval + bounded caches, Teams bot HMAC integration, enterprise Entra JWT validator, and React PKCE SPA.
- **Pending External Approvals:** Microsoft Entra App Developer permission (`403 Forbidden` during Module 15), `ChannelMessage.Read.Group` Graph consent, and approved HTTPS tunnel/hosting endpoint.
- **Recommended Module 20 Deployment Plan:** (1) Obtain Entra App registration & Graph consent, (2) verify live Entra token + PKCE login + Teams Dev Tunnel E2E, (3) enable `AUTH_MODE=enterprise`, and (4) enable `SYNC_SCHEDULER_ENABLED=true` for authorized live workspaces.
